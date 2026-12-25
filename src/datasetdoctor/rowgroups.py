"""Read a few rows straight from a remote Parquet file, one row group at a time.

The row API of Hugging Face is convenient but refuses bursts from one address, which a public
server hits quickly. Files converted by Hugging Face use small row groups (1,000 rows), so the very
same rows can be read with a handful of range requests instead.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

MAX_UNCOMPRESSED = 64_000_000


@dataclass(frozen=True)
class Group:
    """One row group of one file, located in the split and in the file."""

    file: int
    index: int
    first_row: int  # position in the split
    rows: int
    start: int  # byte range in the file
    size: int
    uncompressed: int


def list_groups(metas: list[Any]) -> list[Group]:
    groups, first = [], 0
    for file, meta in enumerate(metas):
        for index in range(meta.num_row_groups):
            g = meta.row_group(index)
            starts, ends = [], []
            for c in range(g.num_columns):
                column = g.column(c)
                offset = column.data_page_offset
                if column.has_dictionary_page and column.dictionary_page_offset:
                    offset = min(offset, column.dictionary_page_offset)
                starts.append(offset)
                ends.append(offset + column.total_compressed_size)
            start = min(starts, default=0)
            groups.append(Group(file, index, first, g.num_rows, start, max(ends, default=0) - start, g.total_byte_size))
            first += g.num_rows
    return groups


def covering(groups: list[Group], start: int, length: int) -> list[Group]:
    return [g for g in groups if g.first_row < start + length and start < g.first_row + g.rows]


class _Slice(io.RawIOBase):
    """A file of which only one byte range is known. Reading anything else is an error, never zeros."""

    def __init__(self, data: bytes, start: int):
        self._data, self._start, self._at = data, start, 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._at

    def seek(self, offset: int, whence: int = 0) -> int:
        base = {0: 0, 1: self._at, 2: self._start + len(self._data)}[whence]
        self._at = base + offset
        return self._at

    def read(self, size: int = -1) -> bytes:
        begin = self._at - self._start
        end = len(self._data) if size < 0 else begin + size
        if begin < 0 or end > len(self._data):
            raise OSError("read outside of the downloaded range")
        self._at += end - begin
        return self._data[begin:end]


def decode(meta: Any, group: Group, data: bytes, start: int, length: int) -> list[tuple[int, dict[str, Any]]]:
    """Rows [start, start + length) of the split that live in this group, as (position, row)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    file = pq.ParquetFile(pa.PythonFile(_Slice(data, group.start), mode="r"), metadata=meta)
    table = file.read_row_group(group.index, use_threads=False)
    low = max(start, group.first_row) - group.first_row
    high = min(start + length, group.first_row + group.rows) - group.first_row
    table = table.slice(low, high - low)
    # Nanosecond timestamps do not fit Python dates: compare them as text, like the row API does.
    columns = {}
    for name, column in zip(table.column_names, table.columns):
        if pa.types.is_timestamp(column.type):
            column = column.cast(pa.string())
        columns[name] = [plain(v) for v in column.to_pylist()]
    return [(group.first_row + low + i, {n: c[i] for n, c in columns.items()}) for i in range(high - low)]


def plain(value: Any) -> Any:
    """Same shapes as the JSON of the row API: no dates, decimals, bytes or NaN."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (timedelta, Decimal)):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return str(value)
