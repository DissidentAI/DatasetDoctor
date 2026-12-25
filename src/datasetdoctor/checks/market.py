"""Simple consistency rules for OHLCV (open, high, low, close, volume) tables."""

from __future__ import annotations

from typing import Any

from ..model import Check, Column, Evidence

_NAMES = {
    "open": {"open", "o", "open_price", "price_open"},
    "high": {"high", "h", "high_price", "price_high"},
    "low": {"low", "l", "low_price", "price_low"},
    "close": {"close", "c", "close_price", "price_close"},
    "volume": {"volume", "v", "vol", "base_volume"},
    "time": {"timestamp", "datetime", "date", "time", "ts", "open_time"},
    "symbol": {"ticker", "symbol", "sym", "pair", "instrument", "asset"},
}
_REL_TOLERANCE = 1e-9


def detect_roles(columns: list[Column]) -> dict[str, str]:
    """Map OHLCV roles to column names. Empty unless all four prices are numeric columns."""
    roles: dict[str, str] = {}
    for role, names in _NAMES.items():
        for c in columns:
            if c.name.strip().lower().replace(" ", "_") in names:
                if role in {"open", "high", "low", "close", "volume"} and c.kind != "number":
                    continue
                roles[role] = c.name
                break
    return roles if all(r in roles for r in ("open", "high", "low", "close")) else {}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _above(a: float, b: float) -> bool:
    return a > b + max(abs(a), abs(b)) * _REL_TOLERANCE


def run(ev: Evidence) -> list[Check]:
    roles = detect_roles(ev.columns)
    if not roles or not ev.rows:
        return []
    prices = ("open", "high", "low", "close")
    bars = []
    for r in ev.rows:
        bar = {k: r.row.get(roles[k]) for k in prices}
        if all(_is_number(v) for v in bar.values()):
            bars.append((r.idx, bar))
    checks = []
    if not bars:
        checks.append(Check("market.range", "not_checked", "unavailable", "sample"))
    else:
        broken = [
            i for i, b in bars
            if _above(max(b["open"], b["close"], b["low"]), b["high"])
            or _above(b["low"], min(b["open"], b["close"]))
        ]
        checks.append(_result("market.range", broken, len(bars)))
        checks.append(_result("market.positive", [i for i, b in bars if min(b.values()) <= 0], len(bars)))

    if "volume" in roles:
        volumes = [(r.idx, v) for r in ev.rows if _is_number(v := r.row.get(roles["volume"]))]
        if volumes:
            check = _result("market.volume", [i for i, v in volumes if v < 0], len(volumes))
            check.params["zero"] = sum(1 for _, v in volumes if v == 0)
            checks.append(check)
        else:
            checks.append(Check("market.volume", "not_checked", "unavailable", "sample"))
    else:
        checks.append(Check("market.volume", "not_checked", "no_column", "sample"))

    checks += _time(ev, roles)
    # Always listed, so nobody reads the lines above as a full market-data validation.
    checks.append(Check("market.beyond", "not_checked", "always", "none"))
    return checks


def _result(check_id: str, broken: list[int], sampled: int) -> Check:
    params = {"count": len(broken), "sampled": sampled}
    if broken:
        return Check(check_id, "warning", "found", "sample", params, rows=broken[:5])
    return Check(check_id, "pass", "none", "sample", params)


def _time(ev: Evidence, roles: dict[str, str]) -> list[Check]:
    if "time" not in roles:
        return [Check("market.keys", "not_checked", "no_column", "sample")]
    symbol = roles.get("symbol")
    seen: set[tuple[Any, Any]] = set()
    repeated: list[int] = []
    backwards: list[int] = []
    pairs = 0
    previous = None
    for r in sorted(ev.rows, key=lambda r: r.idx):
        moment = r.row.get(roles["time"])
        name = r.row.get(symbol) if symbol else None
        if moment is None:
            previous = None
            continue
        if (name, moment) in seen:
            repeated.append(r.idx)
        seen.add((name, moment))
        # Order is only meaningful between neighbouring rows of the same instrument.
        if previous and previous[0] == r.idx - 1 and previous[1] == name and type(previous[2]) is type(moment):
            pairs += 1
            if moment < previous[2]:
                backwards.append(r.idx)
        previous = (r.idx, name, moment)
    checks = [_result("market.keys", repeated, len(ev.rows))]
    checks[0].params["key"] = [n for n in (symbol, roles["time"]) if n]
    if pairs:
        checks.append(_result("market.order", backwards, pairs))
    else:
        checks.append(Check("market.order", "not_checked", "unavailable", "sample"))
    return checks
