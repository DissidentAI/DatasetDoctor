"""Checks that look at the bounded row sample. They describe the sample, never the dataset."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from typing import Any

from ..model import Check, Column, Evidence, unread
from .market import detect_roles

PLACEHOLDERS = {
    "", "?", "-", "--", "n/a", "na", "#n/a", "nan", "null", "(null)", "none", "nil",
    "unknown", "undefined", "missing", "tbd",
}
_NUMBER = re.compile(r"^[+-]?(\d+(\.\d+)?|\.\d+)([eE][+-]?\d+)?$")
_LEADING_ZERO = re.compile(r"^[+-]?0\d")
# UTF-8 read as Latin-1 / cp1252, or characters already lost.
_MOJIBAKE = re.compile(r"\ufffd|Ã[\u0080-\u00bf©¨ª´»§¢¼\u2030]|â€[™œ\u009d˜“”\u0153]|Â[\u00a0«»°©®]")
# Bounded on purpose: an open-ended pattern is quadratic on long unbroken text (base64, DNA...).
_EMAIL = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]{1,64}@(?:[A-Za-z0-9-]{1,63}\.){1,6}[A-Za-z]{2,24}(?![A-Za-z0-9])"
)

IDS = ("sample.duplicates", "sample.empty", "sample.types", "sample.mixed",
       "sample.placeholders", "sample.encoding", "sample.emails")


def run(ev: Evidence) -> list[Check]:
    if not ev.rows:
        if ev.sample_state == "empty":
            return [Check(i, "not_checked", "no_rows", "none") for i in IDS]
        return [unread(i, ev.sample_state) for i in IDS]
    return [_duplicates(ev), _empty(ev), _types(ev), _mixed(ev), _placeholders(ev), _encoding(ev), _emails(ev)]


def _duplicates(ev: Evidence) -> Check:
    comparable = [c.name for c in ev.columns]
    rows = [r for r in ev.rows if not r.truncated]
    # Images and audio arrive as signed links, so two identical rows never look identical, and
    # comparing only the other columns would call every "label = 3" row a duplicate.
    if any(c.kind == "media" for c in ev.columns) or not rows:
        return Check("sample.duplicates", "not_checked", "not_comparable", "sample")
    seen: dict[str, int] = {}
    repeated: list[int] = []
    for r in rows:
        key = json.dumps([r.row.get(n) for n in comparable], sort_keys=True, ensure_ascii=False)
        if key in seen:
            repeated.append(r.idx)
        else:
            seen[key] = r.idx
    params = {"count": len(repeated), "sampled": len(rows), "skipped": len(ev.rows) - len(rows)}
    if repeated:
        return Check("sample.duplicates", "warning", "found", "sample", params, rows=repeated[:5])
    return Check("sample.duplicates", "pass", "none", "sample", params)


def _empty(ev: Evidence) -> Check:
    empty = [
        c.name for c in ev.columns
        if all(r.row.get(c.name) is None or r.row.get(c.name) in ("", [], {}) for r in ev.rows)
    ]
    params = {"sampled": len(ev.rows), "names": empty[:6], "count": len(ev.columns)}
    if empty:
        return Check("sample.empty", "warning", "found", "sample", params, empty)
    return Check("sample.empty", "pass", "none", "sample", params)


def _fits(column: Column, value: Any) -> bool:
    if value is None:
        return True
    dtype = column.dtype or ""
    if column.kind == "category":
        if isinstance(value, bool) or not isinstance(value, int):
            return False
        return value >= -1 and (column.n_classes is None or value < column.n_classes)
    if column.kind == "number":
        if isinstance(value, bool):
            return False
        if dtype.startswith("uint"):
            return isinstance(value, int) and value >= 0
        if dtype.startswith("int"):
            return isinstance(value, int)
        if dtype.startswith("decimal"):
            return isinstance(value, (int, float, str))
        return isinstance(value, (int, float)) and math.isfinite(value)
    if column.kind == "boolean":
        return isinstance(value, bool)
    if column.kind in {"text", "datetime"}:
        return isinstance(value, str)
    return True


def _types(ev: Evidence) -> Check:
    bad: Counter[str] = Counter()
    rows: list[int] = []
    for r in ev.rows:
        for c in ev.columns:
            if c.name not in r.truncated and not _fits(c, r.row.get(c.name)):
                bad[c.name] += 1
                if len(rows) < 5 and r.idx not in rows:
                    rows.append(r.idx)
    if bad:
        params = {"names": list(bad)[:6], "count": sum(bad.values())}
        return Check("sample.types", "warning", "found", "sample", params, list(bad), rows)
    return Check("sample.types", "pass", "none", "sample", {"sampled": len(ev.rows)})


def _texts(ev: Evidence, column: Column) -> list[tuple[int, str]]:
    return [(r.idx, v) for r in ev.rows if isinstance(v := r.row.get(column.name), str)]


def _mixed(ev: Evidence) -> Check:
    texts = [c for c in ev.columns if c.kind == "text"]
    if not texts:
        return Check("sample.mixed", "not_checked", "no_text", "sample")
    numbers, mixed = [], []
    for c in texts:
        values = [v.strip() for _, v in _texts(ev, c) if v.strip().lower() not in PLACEHOLDERS]
        if len(values) < 20 or any(_LEADING_ZERO.match(v) and "." not in v for v in values):
            continue
        share = sum(1 for v in values if _NUMBER.match(v)) / len(values)
        if share >= 0.95:
            numbers.append(c.name)
        elif share >= 0.10:
            mixed.append(c.name)
    if mixed:
        params = {"names": mixed[:6], "count": len(mixed)}
        return Check("sample.mixed", "warning", "mixed", "sample", params, mixed + numbers)
    if numbers:
        params = {"names": numbers[:6], "count": len(numbers)}
        return Check("sample.mixed", "warning", "numbers", "sample", params, numbers)
    return Check("sample.mixed", "pass", "none", "sample", {"count": len(texts)})


def _placeholders(ev: Evidence) -> Check:
    symbol = detect_roles(ev.columns).get("symbol")  # "NA" and "NAN" can be real tickers
    texts = [c for c in ev.columns if c.kind == "text" and c.name != symbol]
    if not texts:
        return Check("sample.placeholders", "not_checked", "symbol_only" if symbol else "no_text", "sample")
    per_column: Counter[str] = Counter()
    tokens: Counter[str] = Counter()
    rows: list[int] = []
    for c in texts:
        for idx, value in _texts(ev, c):
            token = value.strip()
            if token.lower() in PLACEHOLDERS:
                per_column[c.name] += 1
                tokens[token] += 1
                if len(rows) < 5 and idx not in rows:
                    rows.append(idx)
    if per_column:
        names = [n for n, _ in per_column.most_common()]
        params = {
            "names": names[:6], "count": sum(per_column.values()), "columns": len(names),
            "tokens": [t or "(empty)" for t, _ in tokens.most_common(3)],
        }
        return Check("sample.placeholders", "warning", "found", "sample", params, names, rows)
    return Check("sample.placeholders", "pass", "none", "sample", {"count": len(texts)})


def _scan(ev: Evidence, check_id: str, pattern: re.Pattern[str]) -> Check:
    texts = [c for c in ev.columns if c.kind == "text"]
    if not texts:
        return Check(check_id, "not_checked", "no_text", "sample")
    hit_rows: list[int] = []
    names: list[str] = []
    for c in texts:
        for idx, value in _texts(ev, c):
            if pattern.search(value):
                hit_rows.append(idx)
                if c.name not in names:
                    names.append(c.name)
    hit_rows = list(dict.fromkeys(hit_rows))
    if hit_rows:
        params = {"names": names[:6], "count": len(hit_rows), "sampled": len(ev.rows)}
        return Check(check_id, "warning", "found", "sample", params, names, hit_rows[:5])
    return Check(check_id, "pass", "none", "sample", {"count": len(texts)})


def _encoding(ev: Evidence) -> Check:
    return _scan(ev, "sample.encoding", _MOJIBAKE)


def _emails(ev: Evidence) -> Check:
    # Only counts and row numbers leave this function: matched values are never stored or shown.
    return _scan(ev, "sample.emails", _EMAIL)
