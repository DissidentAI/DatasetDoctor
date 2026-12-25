"""Run one audit: gather bounded evidence, run the checks, assemble a language-neutral report."""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from . import __version__
from .checks import run_checks
from .checks.docs import declared_license
from .checks.market import detect_roles
from .hub import TECHNICAL_FAILURES, Fetch, HubClient, Meter
from .ids import DatasetRef
from .model import Evidence, SampleRow, Window, make_column

SCHEMA_VERSION = 1
PARQUET_EXPLORER = "https://dissidentai.github.io/ParquetExplorer/"
Emit = Callable[[dict[str, Any]], Awaitable[None]]


class AuditError(Exception):
    """The audit cannot start at all. `code` is stable and translated by the interface."""

    def __init__(self, code: str, http: int = 502):
        super().__init__(code)
        self.code = code
        self.http = http


async def _silent(_: dict[str, Any]) -> None:
    return None


def plan_windows(total: int, windows: int, length: int) -> list[Window]:
    """Evenly spaced, deterministic windows: the same dataset revision gives the same sample."""
    if total <= 0:
        return []
    if total <= windows * length:
        return [Window(start, min(length, total - start)) for start in range(0, total, length)]
    last = total - length
    return [Window(round(i * last / (windows - 1)), length) for i in range(windows)]


class Audit:
    def __init__(self, client: HubClient, ref: DatasetRef, emit: Emit | None = None):
        self.client = client
        self.ref = ref
        self.meter = Meter(client.limits)
        self.emit = emit or _silent
        self.sources: list[dict[str, Any]] = []
        self.gate = asyncio.Semaphore(client.limits.concurrency)

    async def _step(self, name: str, call: Awaitable[Fetch]) -> Fetch:
        async with self.gate:
            result = await call
        source = {"name": name, "state": result.state, "http": result.http, "ms": result.ms, "bytes": result.bytes}
        self.sources.append(source)
        await self.emit({"type": "step", **source, "total_bytes": self.meter.bytes})
        return result

    async def run(self) -> dict[str, Any]:
        client, meter = self.client, self.meter
        info = await self._step("hub", client.dataset_info(meter, self.ref.id))
        if not info.ok:
            raise AuditError(*{
                "denied": ("not_found_or_private", 404), "not_found": ("not_found_or_private", 404),
                "rate_limited": ("hub_rate_limited", 503), "timeout": ("hub_timeout", 504),
            }.get(info.state, ("hub_unavailable", 502)))
        hub = info.data
        if not isinstance(hub, dict) or not hub.get("id"):
            raise AuditError("hub_unavailable", 502)
        if hub.get("private"):
            raise AuditError("not_found_or_private", 404)

        ev = Evidence(dataset=hub["id"], hub=hub, gated=bool(hub.get("gated")))
        await self.emit({"type": "dataset", "id": ev.dataset, "gated": ev.gated})
        if ev.gated:
            # Gated data needs a login. We have none by design, so only the public card metadata is used.
            ev.sample_state = ev.footer_state = "denied"
            ev.size = ev.parquet = ev.statistics = Fetch("denied")
            ev.readme = await self._step("readme", client.readme(meter, ev.dataset))
            available: list[dict[str, str]] = []
        else:
            available = await self._gather(ev)
        return self._report(ev, available)

    async def _gather(self, ev: Evidence) -> list[dict[str, str]]:
        client, meter = self.client, self.meter
        splits, ev.viewer, ev.size, ev.readme = await asyncio.gather(
            self._step("splits", client.viewer(meter, "splits", dataset=ev.dataset)),
            self._step("is-valid", client.viewer(meter, "is-valid", dataset=ev.dataset)),
            self._step("size", client.viewer(meter, "size", dataset=ev.dataset)),
            self._step("readme", client.readme(meter, ev.dataset)),
        )
        available = splits.data.get("splits", []) if splits.ok else []
        if splits.ok:
            ev.failed_configs = sorted({f.get("config") or "?" for f in splits.data.get("failed", [])})
        self._select(ev, available)
        if ev.config is None:
            ev.sample_state = splits.state if not splits.ok else "unavailable"
            return available
        self._apply_size(ev)
        await self.emit({"type": "size", "rows": ev.total_rows, "estimated": ev.rows_estimated,
                         "viewer_rows": ev.viewer_rows, "config": ev.config, "split": ev.split})

        where = {"dataset": ev.dataset, "config": ev.config}
        info, ev.statistics, ev.parquet, _ = await asyncio.gather(
            self._step("info", client.viewer(meter, "info", **where)),
            self._step("statistics", client.viewer(meter, "statistics", **where, split=ev.split)),
            self._step("parquet", client.viewer(meter, "parquet", **where)),
            self._sample(ev),
        )
        if ev.statistics.ok and not isinstance(ev.statistics.data.get("statistics"), list):
            ev.statistics.state = "invalid"
        if ev.statistics.ok:
            await self.emit({"type": "stats", "rows": ev.stats_rows, "partial": bool(ev.statistics.data.get("partial"))})
        if not ev.columns and info.ok:
            features = (info.data.get("dataset_info") or {}).get("features") or {}
            if isinstance(features, dict):
                ev.columns = [make_column(name, spec) for name, spec in features.items()]
        if ev.parquet.ok:
            ev.viewer_partial = ev.viewer_partial or bool(ev.parquet.data.get("partial"))
            ev.parquet_files = [
                f for f in ev.parquet.data.get("parquet_files", [])
                if f.get("split") == ev.split and f.get("config") == ev.config
            ]
        await self._footers(ev)
        return available

    def _select(self, ev: Evidence, available: list[dict[str, str]]) -> None:
        """Pick the requested config/split, else the conventional default, else the first one."""
        if not available:
            return
        configs = list(dict.fromkeys(s["config"] for s in available))
        if self.ref.config and self.ref.config not in configs:
            raise AuditError("unknown_config", 404)
        ev.config = self.ref.config or ("default" if "default" in configs else configs[0])
        splits = [s["split"] for s in available if s["config"] == ev.config]
        if self.ref.split and self.ref.split not in splits:
            raise AuditError("unknown_split", 404)
        ev.split = self.ref.split or ("train" if "train" in splits else splits[0])

    def _apply_size(self, ev: Evidence) -> None:
        if not ev.size.ok:
            return
        ev.viewer_partial = bool(ev.size.data.get("partial"))
        for s in (ev.size.data.get("size") or {}).get("splits", []):
            if s.get("config") == ev.config and s.get("split") == ev.split:
                ev.viewer_rows = s.get("num_rows")
                estimate = s.get("estimated_num_rows")
                ev.rows_estimated = estimate is not None and estimate != ev.viewer_rows
                ev.total_rows = estimate if ev.rows_estimated else ev.viewer_rows
                ev.viewer_partial = ev.viewer_partial and ev.rows_estimated

    async def _sample(self, ev: Evidence) -> None:
        limits = self.client.limits
        if ev.viewer_rows == 0:
            ev.sample_state = "empty"
            return
        # The first window tells us how heavy a row is, and the row count if /size did not.
        head = Window(0, min(limits.window_rows, ev.viewer_rows or limits.window_rows))
        first = await self._window(ev, head)
        for pause in limits.backoff_s:
            if first.state != "rate_limited" or not await self._pause(pause):
                break
            first = await self._window(ev, head)
        if not first.ok:
            await self._first_rows(ev, first.state)
            return
        if ev.viewer_rows is None:
            ev.viewer_rows = first.data.get("num_rows_total")
            ev.total_rows = ev.total_rows if ev.total_rows is not None else ev.viewer_rows
            ev.viewer_partial = ev.viewer_partial or bool(first.data.get("partial"))
        if not ev.rows:
            ev.sample_state = "empty"
            return
        # Reserve a quarter of the byte budget for footers and slower metadata calls.
        per_row = max(1, first.bytes // max(1, len(ev.rows)))
        spare = self.meter.bytes_left - limits.max_bytes // 4
        length = min(limits.window_rows, max(1, spare // max(1, (limits.sample_windows - 1) * per_row)))
        if spare > 0:
            planned = plan_windows(ev.viewer_rows or 0, limits.sample_windows, limits.window_rows)[1:]
            for w in planned:
                w.length = min(w.length, length)
            await asyncio.gather(*(self._window(ev, w) for w in planned))
            for pause in limits.backoff_s:
                refused = [w for w in planned if w.state == "rate_limited"]
                if not refused or not await self._pause(pause):
                    break
                for w in refused:  # one at a time: the point is to slow down
                    await self._window(ev, w)
        ev.rows = sorted({r.idx: r for r in ev.rows}.values(), key=lambda r: r.idx)
        ev.windows.sort(key=lambda w: w.start)
        ev.sample_state = "ok"

    async def _pause(self, seconds: float) -> bool:
        """Wait before a retry, unless the audit would run out of time."""
        if self.meter.seconds_left < seconds + 8:
            return False
        await asyncio.sleep(seconds)
        return True

    async def _window(self, ev: Evidence, window: Window) -> Fetch:
        result = await self._step("rows", self.client.viewer(
            self.meter, "rows", dataset=ev.dataset, config=ev.config, split=ev.split,
            offset=window.start, length=window.length,
        ))
        window.state = result.state
        if result.ok:
            self._take_rows(ev, result, window)
        if result.ok or window.start:
            if window not in ev.windows:
                ev.windows.append(window)
            await self.emit({"type": "window", **asdict(window)})
        return result

    async def _first_rows(self, ev: Evidence, reason: str) -> None:
        """Fallback when random access is not available: the preview of the first rows."""
        result = await self._step("first-rows", self.client.viewer(
            self.meter, "first-rows", dataset=ev.dataset, config=ev.config, split=ev.split,
        ))
        if not result.ok:
            ev.sample_state = reason
            return
        window = Window(0, 0)
        self._take_rows(ev, result, window)
        window.length = window.rows
        if ev.rows:
            ev.windows.append(window)
            await self.emit({"type": "window", **asdict(window)})
        ev.sample_state = "ok" if ev.rows else "empty"

    @staticmethod
    def _take_rows(ev: Evidence, result: Fetch, window: Window) -> None:
        if not ev.columns:
            ev.columns = [make_column(f["name"], f["type"]) for f in result.data.get("features", [])]
        rows = [SampleRow(r["row_idx"], r["row"], tuple(r.get("truncated_cells") or ())) for r in result.data.get("rows", [])]
        window.rows = len(rows)
        ev.rows.extend(rows)

    async def _footers(self, ev: Evidence) -> None:
        files = ev.parquet_files
        if not files:
            return
        limits = self.client.limits
        count = min(limits.footer_files, len(files))
        picks = sorted({round(i * (len(files) - 1) / max(1, count - 1)) for i in range(count)})
        results = await asyncio.gather(*(
            self._step("footer", self.client.parquet_footer(self.meter, files[i]["url"], files[i].get("size")))
            for i in picks
        ))
        for i, result in zip(picks, results):
            if result.ok:
                ev.footers.append({"file": files[i].get("filename"), "size": files[i].get("size"), **result.data})
        ev.footer_state = "ok" if ev.footers else results[0].state

    def _degraded(self, ev: Evidence) -> list[str]:
        """Technical failures that still hurt the report, retries included."""
        lost = {s["state"] for s in self.sources if s["name"] != "rows"}
        lost |= {w.state for w in ev.windows}
        if ev.sample_state not in {"ok", "empty"} or any(s["name"] == "first-rows" for s in self.sources):
            lost |= {s["state"] for s in self.sources if s["name"] == "rows"}
        return sorted(lost & TECHNICAL_FAILURES)

    # Report --------------------------------------------------------------------

    def _report(self, ev: Evidence, available: list[dict[str, str]]) -> dict[str, Any]:
        hub, limits = ev.hub, self.client.limits
        checks = run_checks(ev)
        tally = Counter(c.status for c in checks)
        size = (ev.size.data.get("size") or {}).get("dataset", {}) if ev.size.ok else {}
        siblings = hub.get("siblings") or []
        windows = [asdict(w) for w in ev.windows]
        partial_stats = ev.statistics.ok and bool(ev.statistics.data.get("partial"))
        return {
            "schema_version": SCHEMA_VERSION,
            "tool": {"name": "DatasetDoctor", "version": __version__},
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "dataset": {
                "id": ev.dataset,
                "url": f"https://huggingface.co/datasets/{ev.dataset}",
                "revision": hub.get("sha"),
                "last_modified": hub.get("lastModified"),
                "gated": ev.gated,
                "license": declared_license(hub),
                "downloads": hub.get("downloads"),
                "likes": hub.get("likes"),
                "repo_files": len(siblings),
                "parquet_explorer_url": (
                    f"{PARQUET_EXPLORER}?dataset={ev.dataset}" if ev.parquet_files and not ev.gated else None
                ),
            },
            "selection": {"config": ev.config, "split": ev.split, "available": available[:500],
                          "available_total": len(available)},
            "size": {
                "rows": ev.total_rows,
                "rows_estimated": ev.rows_estimated,
                "viewer_rows": ev.viewer_rows,
                "viewer_partial": ev.viewer_partial,
                "columns": len(ev.columns) or None,
                "dataset_rows": size.get("estimated_num_rows") or size.get("num_rows"),
                "dataset_bytes": size.get("num_bytes_original_files") or size.get("num_bytes_parquet_files"),
                "parquet_bytes": sum(f.get("size") or 0 for f in ev.parquet_files) or None,
            },
            "coverage": {
                "sampled_rows": len(ev.rows),
                "full_read": ev.full_read,
                "windows": windows,
                "stats_rows": ev.stats_rows,
                "stats_partial": partial_stats,
                "bytes_read": self.meter.bytes,
                "requests": self.meter.requests,
                "duration_ms": int(self.meter.elapsed * 1000),
            },
            "columns": [asdict(c) for c in ev.columns],
            "statistics": {
                "state": ev.statistics.state,
                "partial": partial_stats,
                "rows": ev.stats_rows,
                "columns": [_trim_stats(c) for c in ev.stats_columns],
            },
            "parquet": {
                "state": ev.parquet.state,
                "files": len(ev.parquet_files),
                "footers": [{k: v for k, v in f.items() if k != "columns"} for f in ev.footers],
            },
            "ohlcv": detect_roles(ev.columns) or None,
            "checks": [{**asdict(c), "group": c.group} for c in checks],
            "tally": {s: tally.get(s, 0) for s in ("pass", "warning", "not_checked", "error")},
            "sources": self.sources,
            "degraded": self._degraded(ev),
            "limits": asdict(limits),
        }


def _trim_stats(column: dict[str, Any], top: int = 12) -> dict[str, Any]:
    stats = column.get("column_statistics") or {}
    out = {"name": column["column_name"], "type": column["column_type"]}
    for key in ("nan_count", "nan_proportion", "min", "max", "mean", "median", "std", "n_unique",
                "no_label_count", "histogram"):
        if stats.get(key) is not None:
            out[key] = stats[key]
    frequencies = stats.get("frequencies")
    if isinstance(frequencies, dict):
        ranked = sorted(frequencies.items(), key=lambda kv: -(kv[1] or 0))
        out["frequencies"] = [[str(k)[:60], v] for k, v in ranked[:top]]
        out["frequencies_other"] = sum(v or 0 for _, v in ranked[top:])
        out["frequencies_hidden"] = max(0, len(ranked) - top)
    return out


async def run_audit(client: HubClient, ref: DatasetRef, emit: Emit | None = None) -> dict[str, Any]:
    return await Audit(client, ref, emit).run()
