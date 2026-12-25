"""Shared data structures. Everything here is language-neutral."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from .hub import OWN_LIMITS, TECHNICAL_FAILURES, Fetch

Status = Literal["pass", "warning", "not_checked", "error"]
# What a finding is based on. Shown next to every result.
Scope = Literal["metadata", "official_stats", "sample", "footers", "readme", "none"]

GROUPS = ("access", "structure", "completeness", "sample", "market", "docs")


@dataclass
class Check:
    id: str
    status: Status
    variant: str
    scope: Scope
    params: dict[str, Any] = field(default_factory=dict)
    columns: list[str] = field(default_factory=list)
    rows: list[int] = field(default_factory=list)

    @property
    def group(self) -> str:
        return self.id.split(".")[0]


def unread(check_id: str, state: str) -> Check:
    """A check whose input could not be read: say precisely why, never guess a result."""
    if state in TECHNICAL_FAILURES:
        return Check(check_id, "error", "failed", "none", {"reason": state})
    if state in OWN_LIMITS:
        return Check(check_id, "not_checked", "limit", "none")
    variant = {"pending": "pending", "denied": "gated"}.get(state, "unavailable")
    return Check(check_id, "not_checked", variant, "none")


@dataclass
class Column:
    name: str
    type: str
    kind: str  # number, text, category, boolean, datetime, list, struct, media, other
    dtype: str | None = None
    n_classes: int | None = None


@dataclass
class SampleRow:
    idx: int
    row: dict[str, Any]
    truncated: tuple[str, ...] = ()


@dataclass
class Window:
    start: int
    length: int
    state: str = "ok"
    rows: int = 0


@dataclass
class Evidence:
    """Everything the checks may look at."""

    dataset: str
    hub: dict[str, Any] = field(default_factory=dict)
    gated: bool = False
    config: str | None = None
    split: str | None = None
    failed_configs: list[str] = field(default_factory=list)
    columns: list[Column] = field(default_factory=list)
    rows: list[SampleRow] = field(default_factory=list)
    windows: list[Window] = field(default_factory=list)
    sample_state: str = "skipped"
    total_rows: int | None = None  # best known size of the split
    rows_estimated: bool = False
    viewer_rows: int | None = None  # rows the dataset viewer can serve
    viewer_partial: bool = False
    viewer: Fetch = field(default_factory=lambda: Fetch("skipped"))
    size: Fetch = field(default_factory=lambda: Fetch("skipped"))
    parquet: Fetch = field(default_factory=lambda: Fetch("skipped"))
    parquet_files: list[dict[str, Any]] = field(default_factory=list)
    statistics: Fetch = field(default_factory=lambda: Fetch("skipped"))
    readme: Fetch = field(default_factory=lambda: Fetch("skipped"))
    footers: list[dict[str, Any]] = field(default_factory=list)
    footer_state: str = "skipped"

    @property
    def full_read(self) -> bool:
        """True when the sample is in fact every row of the split."""
        return (
            bool(self.rows)
            and not self.viewer_partial
            and not self.rows_estimated
            and self.total_rows is not None
            and len({r.idx for r in self.rows}) >= self.total_rows
        )

    @property
    def stats_columns(self) -> list[dict[str, Any]]:
        return self.statistics.data["statistics"] if self.statistics.ok else []

    @property
    def stats_rows(self) -> int | None:
        return self.statistics.data.get("num_examples") if self.statistics.ok else None


_NUMBER = ("int", "uint", "float", "double", "decimal")
_TIME = ("timestamp", "date", "time", "duration")
_MEDIA = {"Image", "Audio", "Video", "Pdf", "Nifti", "Mesh"}


def describe_type(spec: Any) -> tuple[str, str]:
    """Return (label, kind) for a `datasets` feature specification."""
    if isinstance(spec, list):
        inner = describe_type(spec[0])[0] if spec else "?"
        return f"list<{inner}>", "list"
    if not isinstance(spec, dict):
        return "unknown", "other"
    kind = spec.get("_type")
    if not isinstance(kind, str):
        return f"struct<{len(spec)}>", "struct"
    if kind == "Value":
        dtype = str(spec.get("dtype", "unknown"))
        if dtype.startswith(_NUMBER):
            return dtype, "number"
        if dtype.startswith(_TIME):
            return dtype, "datetime"
        if dtype == "bool":
            return dtype, "boolean"
        if "string" in dtype:
            return dtype, "text"
        return dtype, "other"
    if kind == "ClassLabel":
        return "ClassLabel", "category"
    if kind in _MEDIA:
        return kind, "media"
    if kind in {"Sequence", "List", "LargeList"}:
        return f"list<{describe_type(spec.get('feature'))[0]}>", "list"
    return kind, "other"


def make_column(name: str, spec: Any) -> Column:
    label, kind = describe_type(spec)
    is_dict = isinstance(spec, dict)
    names = spec.get("names") if is_dict else None
    return Column(
        name=name,
        type=label,
        kind=kind,
        dtype=spec.get("dtype") if is_dict and isinstance(spec.get("dtype"), str) else None,
        n_classes=len(names) if kind == "category" and isinstance(names, list) else None,
    )
