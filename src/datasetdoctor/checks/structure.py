"""Access, size, schema and Parquet layout."""

from __future__ import annotations

from ..model import Check, Evidence, unread


def run(ev: Evidence) -> list[Check]:
    return [_public(ev), _viewer(ev), _configs(ev), _size(ev), _schema(ev), _parquet(ev), _footers(ev)]


def _public(ev: Evidence) -> Check:
    if ev.gated:
        return Check("access.public", "warning", "gated", "metadata")
    if ev.hub.get("disabled"):
        return Check("access.public", "warning", "disabled", "metadata")
    return Check("access.public", "pass", "ok", "metadata")


def _viewer(ev: Evidence) -> Check:
    if ev.gated:
        return Check("access.viewer", "not_checked", "gated", "none")
    if ev.viewer_partial:
        params = {"rows": ev.viewer_rows, "total": ev.total_rows}
        known = ev.viewer_rows is not None and ev.rows_estimated
        return Check("access.viewer", "warning", "partial" if known else "partial_unknown", "metadata", params)
    if ev.viewer.ok:
        flags = ev.viewer.data
        if flags.get("viewer") or flags.get("preview"):
            missing = [k for k in ("viewer", "statistics") if not flags.get(k)]
            if missing:
                return Check("access.viewer", "warning", "limited", "metadata", {"missing": missing})
            return Check("access.viewer", "pass", "ok", "metadata")
        return Check("access.viewer", "warning", "off", "metadata")
    return unread("access.viewer", ev.viewer.state)


def _configs(ev: Evidence) -> Check:
    if ev.failed_configs:
        return Check("structure.configs", "warning", "failed", "metadata", {"names": ev.failed_configs[:5]})
    if ev.config is None:
        return unread("structure.configs", "denied" if ev.gated else "unavailable")
    return Check("structure.configs", "pass", "ok", "metadata", {"config": ev.config, "split": ev.split})


def _size(ev: Evidence) -> Check:
    if ev.total_rows is not None:
        variant = "estimated" if ev.rows_estimated else "ok"
        return Check("structure.size", "pass", variant, "metadata", {"rows": ev.total_rows})
    return unread("structure.size", ev.size.state)


def _schema(ev: Evidence) -> Check:
    if not ev.columns:
        return unread("structure.schema", "denied" if ev.gated else "unavailable")
    lowered: dict[str, list[str]] = {}
    for column in ev.columns:
        lowered.setdefault(column.name.strip().lower(), []).append(column.name)
    clashes = [name for names in lowered.values() if len(names) > 1 for name in names]
    unnamed = [c.name for c in ev.columns if not c.name.strip() or c.name.lower().startswith("unnamed:")
               or c.name == "__index_level_0__"]
    if clashes:
        return Check("structure.schema", "warning", "clash", "metadata", {"names": clashes[:6]}, clashes)
    if unnamed:
        return Check("structure.schema", "warning", "index", "metadata", {"names": unnamed[:6]}, unnamed)
    return Check("structure.schema", "pass", "ok", "metadata", {"count": len(ev.columns)})


def _parquet(ev: Evidence) -> Check:
    if ev.parquet_files:
        params = {"files": len(ev.parquet_files), "bytes": sum(f.get("size") or 0 for f in ev.parquet_files)}
        return Check("structure.parquet", "pass", "ok", "metadata", params)
    return unread("structure.parquet", ev.parquet.state)


def _footers(ev: Evidence) -> Check:
    total = len(ev.parquet_files)
    if not ev.footers:
        return unread("structure.footers", ev.footer_state)
    params = {"read": len(ev.footers), "files": total}
    if len(ev.footers) == 1:
        variant = "single" if total == 1 else "one_of_many"
        status = "pass" if total == 1 else "not_checked"
        return Check("structure.footers", status, variant, "footers", params)
    reference = {name: kind for name, kind in ev.footers[0]["columns"]}
    drift: list[str] = []
    for footer in ev.footers[1:]:
        other = {name: kind for name, kind in footer["columns"]}
        drift += [n for n in {**reference, **other} if reference.get(n) != other.get(n) and n not in drift]
    if drift:
        return Check("structure.footers", "warning", "drift", "footers", {**params, "names": drift[:6]}, drift)
    return Check("structure.footers", "pass", "ok", "footers", params)
