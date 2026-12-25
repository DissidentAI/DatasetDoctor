"""Caching, de-duplication and rate limiting around the audit."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict, deque
from typing import Any

from .audit import AuditError, Emit, run_audit
from .hub import HubClient
from .ids import DatasetRef

FRESH_S = 60 * 60
DEGRADED_S = 60
ERROR_S = 60


class Busy(Exception):
    """Too many fresh audits. Cached reports are never limited."""


def _same_data(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return bool(a["dataset"]["revision"]) and a["dataset"]["revision"] == b["dataset"]["revision"]


class RateLimiter:
    def __init__(self, per_client: int = 12, overall: int = 60, window_s: float = 60.0):
        self.per_client, self.overall, self.window_s = per_client, overall, window_s
        self._clients: dict[str, deque[float]] = {}
        self._all: deque[float] = deque()

    def take(self, client: str) -> None:
        now = time.monotonic()
        mine = self._clients.setdefault(client, deque())
        for queue in (mine, self._all):
            while queue and now - queue[0] > self.window_s:
                queue.popleft()
        if len(mine) >= self.per_client or len(self._all) >= self.overall:
            raise Busy
        mine.append(now)
        self._all.append(now)
        if len(self._clients) > 2000:  # addresses live in memory only, and only briefly
            self._clients = {k: q for k, q in self._clients.items() if q and now - q[-1] <= self.window_s}


class AuditService:
    def __init__(self, client: HubClient, *, max_entries: int = 256, parallel: int = 4, limiter: RateLimiter | None = None):
        self.client = client
        self.limiter = limiter or RateLimiter()
        self._cache: OrderedDict[tuple, tuple[float, Any]] = OrderedDict()
        self._complete: OrderedDict[tuple, dict[str, Any]] = OrderedDict()
        self._locks: dict[tuple, asyncio.Lock] = {}
        self._slots = asyncio.Semaphore(parallel)
        self._max = max_entries

    @staticmethod
    def _key(ref: DatasetRef) -> tuple:
        return (ref.id.lower(), ref.config, ref.split)

    def cached(self, ref: DatasetRef) -> dict[str, Any] | None:
        entry = self._cache.get(self._key(ref))
        if entry is None or entry[0] < time.monotonic():
            return None
        self._cache.move_to_end(self._key(ref))
        if isinstance(entry[1], AuditError):
            raise entry[1]
        return entry[1]

    def last(self, ref: DatasetRef) -> dict[str, Any] | None:
        """The best report known for this dataset, even if it is due for a new audit. Never audits."""
        entry = self._cache.get(self._key(ref))
        recent = entry[1] if entry and not isinstance(entry[1], AuditError) else None
        return self._complete.get(self._key(ref)) or recent

    def _store(self, ref: DatasetRef, value: Any, ttl: float) -> None:
        self._cache[self._key(ref)] = (time.monotonic() + ttl, value)
        while len(self._cache) > self._max:
            self._cache.popitem(last=False)

    async def audit(self, ref: DatasetRef, *, client_id: str = "local", refresh: bool = False,
                    emit: Emit | None = None) -> dict[str, Any]:
        if not refresh and (hit := self.cached(ref)):
            return hit
        key, asked = self._key(ref), time.monotonic()
        lock = self._locks.setdefault(key, asyncio.Lock())
        try:
            async with lock:
                # Someone may have finished the same audit while we were waiting.
                if (not refresh or time.monotonic() - asked > 0.05) and (hit := self.cached(ref)):
                    return hit
                self.limiter.take(client_id)
                async with self._slots:
                    try:
                        report = await run_audit(self.client, ref, emit)
                    except AuditError as error:
                        self._store(ref, error, ERROR_S)
                        raise
                if report["degraded"] and (better := self._complete.get(key)) and _same_data(better, report):
                    # Same revision, same deterministic sample: the complete report describes the same data.
                    report = better
                self._store(ref, report, DEGRADED_S if report["degraded"] else FRESH_S)
                if not report["degraded"]:
                    self._complete[key] = report
                    while len(self._complete) > self._max:
                        self._complete.popitem(last=False)
                return report
        finally:
            if not lock.locked():
                self._locks.pop(key, None)
