"""A deliberately small HTTP client for the public Hugging Face endpoints.

- Only Hugging Face hosts can be reached, redirects included.
- No token is ever read or sent, so private data cannot leak into a report.
- Every byte is counted against a per-audit budget.
- Failures are values, not exceptions: the report shows them as they are.
"""

from __future__ import annotations

import asyncio
import io
import json
import struct
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import quote, urljoin, urlsplit

import httpx

from . import __version__
from .limits import DEFAULT_LIMITS, Limits
from .rowgroups import Group, decode

HUB = "https://huggingface.co"
VIEWER = "https://datasets-server.huggingface.co"
_REDIRECTS = {301, 302, 303, 307, 308}

State = Literal[
    "ok", "not_found", "denied", "rate_limited", "timeout", "pending",
    "unsupported", "unavailable", "too_large", "budget", "invalid", "skipped",
]
# States that mean "we tried and something broke", as opposed to "there is nothing to read".
TECHNICAL_FAILURES = {"rate_limited", "timeout", "unavailable", "invalid"}
# States that mean "DatasetDoctor stopped on purpose".
OWN_LIMITS = {"too_large", "budget"}


def host_allowed(url: str) -> bool:
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme != "https" or parts.username or parts.password or parts.port not in {None, 443}:
        return False
    return host in {"huggingface.co", "hf.co"} or host.endswith((".huggingface.co", ".hf.co"))


@dataclass
class Fetch:
    state: State
    data: Any = None
    http: int | None = None
    bytes: int = 0
    ms: int = 0
    detail: str | None = None

    @property
    def ok(self) -> bool:
        return self.state == "ok"


@dataclass
class Meter:
    """Budget of one audit."""

    limits: Limits = DEFAULT_LIMITS
    bytes: int = 0
    requests: int = 0
    started: float = field(default_factory=time.monotonic)

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self.started

    @property
    def seconds_left(self) -> float:
        return self.limits.audit_deadline_s - self.elapsed

    @property
    def bytes_left(self) -> int:
        return max(0, self.limits.max_bytes - self.bytes)


class Pace:
    """Shared by every audit of the process: a budget of row API calls, and a pause after a refusal."""

    def __init__(self, per_minute: int, cooldown_s: float):
        self.per_minute, self.cooldown_s = per_minute, cooldown_s
        self._calls: deque[float] = deque()
        self._blocked_until = 0.0
        self._refusals = 0

    def delay(self) -> float:
        now = time.monotonic()
        while self._calls and now - self._calls[0] > 60:
            self._calls.popleft()
        full = self._calls[0] + 60 - now if len(self._calls) >= self.per_minute else 0.0
        return max(full, self._blocked_until - now, 0.0)

    def take(self) -> None:
        self._calls.append(time.monotonic())

    def accepted(self) -> None:
        self._refusals = 0

    def refused(self) -> None:
        """4 seconds, then 8, then 16... Calls already in flight count as one refusal."""
        now = time.monotonic()
        if now < self._blocked_until:
            return
        self._blocked_until = now + min(60.0, self.cooldown_s * 2 ** self._refusals)
        self._refusals += 1


class HubClient:
    def __init__(self, limits: Limits = DEFAULT_LIMITS, transport: httpx.AsyncBaseTransport | None = None):
        self.limits = limits
        self.pace = Pace(limits.row_calls_per_minute, limits.cooldown_s)
        # trust_env=False: never pick up a .netrc or HF credentials from the host machine.
        self._http = httpx.AsyncClient(
            transport=transport,
            timeout=httpx.Timeout(limits.request_timeout_s),
            follow_redirects=False,
            trust_env=False,
            headers={"User-Agent": f"DatasetDoctor/{__version__}"},
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def fetch(
        self,
        meter: Meter,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        expect: Literal["json", "text", "bytes"] = "json",
        headers: dict[str, str] | None = None,
        cap: int | None = None,
        retry: bool = True,
    ) -> Fetch:
        result = await self._attempt(meter, url, params, expect, headers, cap)
        if retry and result.state in {"unavailable", "timeout"} and meter.seconds_left > 5:
            await asyncio.sleep(0.4)
            second = await self._attempt(meter, url, params, expect, headers, cap)
            second.ms += result.ms
            second.bytes += result.bytes
            return second
        return result

    async def _attempt(self, meter, url, params, expect, headers, cap) -> Fetch:
        limits = meter.limits
        if meter.requests >= limits.max_requests or meter.bytes_left == 0:
            return Fetch("budget")
        time_left = min(limits.request_timeout_s, meter.seconds_left)
        if time_left <= 0.05:
            return Fetch("timeout", detail="audit deadline reached")
        cap = min(cap or limits.max_response_bytes, limits.max_response_bytes, meter.bytes_left)
        started = time.monotonic()
        spent = 0

        def done(state: State, **kw) -> Fetch:
            return Fetch(state, bytes=spent, ms=int((time.monotonic() - started) * 1000), **kw)

        try:
            async with asyncio.timeout(time_left):
                for _ in range(4):
                    if not host_allowed(url):
                        return done("invalid", detail="blocked host")
                    meter.requests += 1
                    async with self._http.stream("GET", url, params=params, headers=headers) as response:
                        if response.status_code in _REDIRECTS and "location" in response.headers:
                            url, params = urljoin(str(response.url), response.headers["location"]), None
                            continue
                        chunks: list[bytes] = []
                        decoded = wire = 0
                        async for chunk in response.aiter_bytes():
                            chunks.append(chunk)
                            decoded += len(chunk)
                            seen = response.num_bytes_downloaded
                            meter.bytes += seen - wire
                            spent += seen - wire
                            wire = seen
                            if wire > cap or decoded > cap * 8:
                                return done("too_large", http=response.status_code)
                        body = b"".join(chunks)
                        return self._classify(response, body, expect, done)
                return done("invalid", detail="too many redirects")
        except TimeoutError:
            return done("timeout")
        except httpx.TimeoutException:
            return done("timeout")
        except httpx.HTTPError as error:
            return done("unavailable", detail=type(error).__name__)

    @staticmethod
    def _classify(response: httpx.Response, body: bytes, expect: str, done) -> Fetch:
        code = response.status_code
        if code in {200, 206}:
            if expect == "bytes":
                return done("ok", data=(body, response.headers.get("content-range")), http=code)
            if expect == "text":
                return done("ok", data=body.decode("utf-8", "replace"), http=code)
            try:
                return done("ok", data=json.loads(body), http=code)
            except ValueError:
                return done("invalid", http=code, detail="malformed JSON")
        error = response.headers.get("x-error-code")
        if error == "ResponseNotReady":
            return done("pending", http=code, detail=error)
        if code in {401, 403}:
            return done("denied", http=code, detail=error)
        if code in {404, 410}:
            return done("not_found", http=code, detail=error)
        if code == 429:
            return done("rate_limited", http=code)
        if code in {400, 422, 501}:
            return done("unsupported", http=code, detail=error)
        return done("unavailable", http=code, detail=error)

    # Endpoints -----------------------------------------------------------------

    async def dataset_info(self, meter: Meter, dataset: str) -> Fetch:
        return await self.fetch(meter, f"{HUB}/api/datasets/{quote(dataset, safe='/')}")

    async def readme(self, meter: Meter, dataset: str) -> Fetch:
        url = f"{HUB}/datasets/{quote(dataset, safe='/')}/raw/main/README.md"
        return await self.fetch(meter, url, expect="text", cap=1024 * 1024)

    async def viewer(self, meter: Meter, endpoint: str, **params: Any) -> Fetch:
        params = {k: v for k, v in params.items() if v is not None}
        return await self.fetch(meter, f"{VIEWER}/{endpoint}", params)

    async def parquet_footer(self, meter: Meter, url: str, size: int | None) -> Fetch:
        """Read only the footer of a Parquet file with HTTP range requests."""
        tail_len = meter.limits.footer_tail_bytes
        if size:
            tail_len = min(tail_len, size)
        first = await self._range(meter, url, tail_len)
        if not first.ok:
            return first
        tail: bytes = first.data
        if len(tail) < 12 or tail[-4:] != b"PAR1":
            return Fetch("invalid", http=first.http, bytes=first.bytes, ms=first.ms, detail="not a Parquet footer")
        footer_len = struct.unpack("<I", tail[-8:-4])[0]
        need = footer_len + 8
        if need > len(tail):
            if need > meter.limits.max_footer_bytes:
                return Fetch("too_large", http=first.http, bytes=first.bytes, ms=first.ms)
            second = await self._range(meter, url, need)
            second.bytes += first.bytes
            second.ms += first.ms
            if not second.ok:
                return second
            first, tail = second, second.data
        try:
            first.data = _parse_footer(tail[-need:])
        except Exception as error:  # pyarrow raises several types on malformed input
            return Fetch("invalid", http=first.http, bytes=first.bytes, ms=first.ms, detail=type(error).__name__)
        return first

    async def _range(self, meter: Meter, url: str, length: int, start: int | None = None) -> Fetch:
        """The last `length` bytes of a file, or `length` bytes from `start`."""
        wanted = f"bytes=-{length}" if start is None else f"bytes={start}-{start + length - 1}"
        # The cap protects us if a server ignores Range and starts sending the whole file.
        result = await self.fetch(meter, url, expect="bytes", headers={"Range": wanted}, cap=length + 1024)
        if result.ok:
            if result.http != 206 and len(result.data[0]) > length:
                result.state = "invalid"
            result.data = result.data[0]
        return result

    async def row_group(self, meter: Meter, url: str, meta: Any, group: Group, spans: list[tuple[int, int]]) -> Fetch:
        """Download one row group and return the rows of each (start, length) span."""
        result = await self._range(meter, url, group.size, group.start)
        if not result.ok:
            return result
        if len(result.data) != group.size:
            result.state = "invalid"
            return result
        try:
            result.data = [await asyncio.to_thread(decode, meta, group, result.data, *span) for span in spans]
        except Exception as error:  # pyarrow raises several types on malformed input
            result.state, result.detail, result.data = "invalid", type(error).__name__, None
        return result


def _parse_footer(footer: bytes) -> dict[str, Any]:
    import pyarrow.parquet as pq

    # Metadata parsing never touches the data pages, so magic + footer is a sufficient "file".
    meta = pq.read_metadata(io.BytesIO(b"PAR1" + footer))
    compression = set()
    if meta.num_row_groups and meta.num_columns:
        group = meta.row_group(0)
        compression = {group.column(i).compression for i in range(meta.num_columns)}
    schema = meta.schema.to_arrow_schema()
    return {
        "rows": meta.num_rows,
        "row_groups": meta.num_row_groups,
        "columns": [[f.name, str(f.type)] for f in schema],
        "created_by": meta.created_by,
        "compression": sorted(compression),
        "footer_bytes": len(footer),
        "_meta": meta,
    }
