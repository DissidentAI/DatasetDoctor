"""Checks computed from the statistics Hugging Face already published."""

from __future__ import annotations

from typing import Any

from ..model import Check, Evidence, unread

MISSING_WARN = 0.05
IMBALANCE_WARN = 10


def run(ev: Evidence) -> list[Check]:
    if not ev.statistics.ok:
        ids = ("completeness.missing", "completeness.constant", "completeness.bounds")
        return [unread(check_id, ev.statistics.state) for check_id in ids]
    return [c for c in (_missing(ev), _constant(ev), _bounds(ev), _labels(ev)) if c]


def _items(ev: Evidence) -> list[tuple[str, str, dict[str, Any]]]:
    return [(c["column_name"], c["column_type"], c.get("column_statistics") or {}) for c in ev.stats_columns]


def _missing(ev: Evidence) -> Check:
    shares = {name: s.get("nan_proportion") or 0 for name, _, s in _items(ev)}
    empty = [n for n, share in shares.items() if share >= 1]
    high = sorted((n for n, share in shares.items() if MISSING_WARN <= share < 1), key=lambda n: -shares[n])
    some = [n for n, share in shares.items() if 0 < share < MISSING_WARN]
    if empty:
        return Check("completeness.missing", "warning", "empty", "official_stats", {"names": empty[:6]}, empty + high)
    if high:
        params = {"names": high[:4], "worst": high[0], "share": shares[high[0]], "count": len(high)}
        return Check("completeness.missing", "warning", "high", "official_stats", params, high)
    if some:
        worst = max(some, key=lambda n: shares[n])
        params = {"worst": worst, "share": shares[worst]}
        return Check("completeness.missing", "pass", "low", "official_stats", params, some)
    return Check("completeness.missing", "pass", "none", "official_stats", {"count": len(shares)})


def _constant(ev: Evidence) -> Check:
    if (ev.stats_rows or 0) < 2:
        return Check("completeness.constant", "not_checked", "too_small", "official_stats")
    constant = []
    for name, kind, s in _items(ev):
        if (s.get("nan_proportion") or 0) >= 1:
            continue
        if kind in {"int", "float", "datetime"} and s.get("min") is not None and s.get("min") == s.get("max"):
            constant.append(name)
        elif kind in {"class_label", "string_label", "bool"}:
            if sum(1 for v in (s.get("frequencies") or {}).values() if v) == 1:
                constant.append(name)
    if constant:
        return Check("completeness.constant", "warning", "found", "official_stats", {"names": constant[:6]}, constant)
    return Check("completeness.constant", "pass", "none", "official_stats")


def looks_like_sentinel(value: Any) -> bool:
    """9999, 99999... or -99, -999...: values people often use for "missing" or "capped"."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        return False
    digits = str(abs(int(value)))
    return set(digits) == {"9"} and len(digits) >= (2 if value < 0 else 4)


def _bounds(ev: Evidence) -> Check:
    numeric = [(n, s) for n, kind, s in _items(ev) if kind in {"int", "float"}]
    if not numeric:
        return Check("completeness.bounds", "not_checked", "no_numbers", "official_stats")
    hits = [(n, v) for n, s in numeric for v in (s.get("min"), s.get("max")) if looks_like_sentinel(v)]
    if hits:
        names = list(dict.fromkeys(n for n, _ in hits))
        params = {"names": names[:6], "value": hits[0][1], "count": len(names)}
        return Check("completeness.bounds", "warning", "found", "official_stats", params, names)
    return Check("completeness.bounds", "pass", "none", "official_stats", {"count": len(numeric)})


_LABEL_NAMES = ("label", "class", "target", "category", "sentiment", "income", "outcome", "survived")


def _labels(ev: Evidence) -> Check | None:
    """Only for columns that are declared as labels, or clearly named like one."""
    candidates = [
        (n, s) for n, kind, s in _items(ev)
        if kind == "class_label" or (kind in {"string_label", "bool"} and n.lower() in _LABEL_NAMES)
    ]
    if not candidates:
        return None
    worst: tuple[float, str, str, str] | None = None
    for name, s in candidates:
        unlabeled = s.get("no_label_count") or 0
        if unlabeled:
            params = {"name": name, "count": unlabeled, "share": s.get("no_label_proportion") or 0}
            return Check("completeness.labels", "warning", "unlabeled", "official_stats", params, [name])
        counts = {k: v for k, v in (s.get("frequencies") or {}).items() if v}
        if len(counts) > 1:
            top, low = max(counts, key=counts.get), min(counts, key=counts.get)
            ratio = counts[top] / counts[low]
            if worst is None or ratio > worst[0]:
                worst = (ratio, name, top, low)
    if worst is None:
        return Check("completeness.labels", "not_checked", "unavailable", "official_stats")
    ratio, name, top, low = worst
    params = {"name": name, "ratio": round(ratio, 1) if ratio < 10 else round(ratio), "top": top, "low": low}
    status, variant = ("warning", "imbalanced") if ratio >= IMBALANCE_WARN else ("pass", "ok")
    return Check("completeness.labels", status, variant, "official_stats", params, [name])
