"""A fake Hugging Face, so every failure mode can be reproduced offline."""

from __future__ import annotations

import io
import json
from typing import Any
from urllib.parse import parse_qs

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from datasetdoctor.audit import run_audit
from datasetdoctor.hub import HubClient
from datasetdoctor.ids import parse_dataset_ref
from datasetdoctor.limits import Limits

GOOD_README = """---
license: mit
---
# Demo

## Source
Collected from a public weather archive between 2001 and 2003, one file per station and per day.

## Processing
Rows were filtered and deduplicated, then every unit was converted to the metric system.

## Usage
```python
from datasets import load_dataset
load_dataset("acme/demo")
```
The columns are `id`, `city` and `score`. Each row is one reading from one station, taken at noon local time.
"""


def value(dtype: str) -> dict[str, str]:
    return {"dtype": dtype, "_type": "Value"}


class FakeHub:
    """Configure what each endpoint returns, then inspect what was requested."""

    def __init__(self) -> None:
        self.id = "acme/demo"
        self.features: dict[str, Any] = {"id": value("int64"), "city": value("string"), "score": value("float64")}
        self.total = 5000
        self.make_row = lambda i: {"id": i, "city": f"City {i}", "score": i / 7}
        self.readme: str | None = GOOD_README
        self.hub: dict[str, Any] = {"cardData": {"license": "mit"}}
        self.stats: dict[str, Any] | None = None
        self.size_split: dict[str, Any] = {}
        self.partial = False
        self.schemas = [pa.schema([("id", pa.int64()), ("city", pa.string())])] * 2
        self.arrow: pa.Schema | None = None  # set it to serve a real Parquet file holding every row
        self._file: bytes | None = None
        self.override: dict[str, Any] = {}
        self.requests: list[httpx.Request] = []

    def _footer_file(self, schema: pa.Schema) -> bytes:
        buffer = io.BytesIO()
        pq.write_table(schema.empty_table(), buffer)
        return buffer.getvalue()

    def parquet_file(self) -> bytes:
        if self._file is None:
            buffer = io.BytesIO()
            table = pa.Table.from_pylist([self.make_row(i) for i in range(self.total)], schema=self.arrow)
            pq.write_table(table, buffer, row_group_size=1000)
            self._file = buffer.getvalue()
        return self._file

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        """Answer as a real network stream, so byte accounting takes the same path as in production."""
        response = await self.answer(request)
        body = response.content

        async def chunks():
            for i in range(0, len(body), 65_536):
                yield body[i:i + 65_536]
        headers = {k: v for k, v in response.headers.items() if k != "content-length"}
        return httpx.Response(response.status_code, headers=headers, content=chunks())

    async def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path, host = request.url.path, request.url.host
        query = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        name = path.strip("/") if host.startswith("datasets-server") else (
            "hub" if path.startswith("/api/") else "readme" if path.endswith("README.md") else "file")
        if name in self.override:
            answer = self.override[name]
            if isinstance(answer, Exception):
                raise answer
            if callable(answer):
                answer = answer(request)
            if answer is not None:
                return answer
        where = {"dataset": self.id, "config": "default", "split": "train"}
        if name == "hub":
            files = [{"rfilename": "README.md"}] if self.readme is not None else []
            return httpx.Response(200, json={"id": self.id, "sha": "abc123", "private": False, "gated": False,
                                             "siblings": files, **self.hub})
        if name == "readme":
            return httpx.Response(404) if self.readme is None else httpx.Response(200, text=self.readme)
        if name == "splits":
            return httpx.Response(200, json={"splits": [where], "pending": [], "failed": []})
        if name == "is-valid":
            return httpx.Response(200, json=dict.fromkeys(("preview", "viewer", "search", "filter", "statistics"), True))
        if name == "size":
            split = {**where, "num_rows": self.total, "estimated_num_rows": None, **self.size_split}
            return httpx.Response(200, json={"partial": self.partial, "size": {
                "dataset": {"num_bytes_original_files": 10**6, "num_rows": self.total}, "splits": [split]}})
        if name == "info":
            return httpx.Response(200, json={"dataset_info": {"features": self.features}})
        if name == "statistics":
            if self.stats is None:
                return httpx.Response(404, headers={"x-error-code": "ResponseNotFound"}, json={"error": "Not found."})
            return httpx.Response(200, json=self.stats)
        if name == "parquet" and self.arrow:
            return httpx.Response(200, json={"partial": self.partial, "parquet_files": [
                {**where, "url": f"https://huggingface.co/datasets/{self.id}/resolve/x/0000.parquet",
                 "filename": "0000.parquet", "size": len(self.parquet_file())}]})
        if name == "file" and self.arrow:
            low, high = request.headers["range"].removeprefix("bytes=").split("-")
            data = self.parquet_file()
            return httpx.Response(206, content=data[int(low):int(high) + 1] if low else data[-int(high):])
        if name == "parquet":
            files = [{**where, "url": f"https://huggingface.co/datasets/{self.id}/resolve/x/{i:04}.parquet",
                      "filename": f"{i:04}.parquet", "size": 10**5} for i in range(len(self.schemas))]
            return httpx.Response(200, json={"parquet_files": files, "partial": self.partial})
        if name == "rows":
            start, length = int(query["offset"]), int(query["length"])
            rows = [{"row_idx": i, "row": self.make_row(i), "truncated_cells": []}
                    for i in range(start, min(self.total, start + length))]
            features = [{"feature_idx": i, "name": k, "type": v} for i, (k, v) in enumerate(self.features.items())]
            return httpx.Response(200, json={"features": features, "rows": rows, "num_rows_total": self.total})
        if name == "first-rows":
            return httpx.Response(500, headers={"x-error-code": "StreamingRowsError"}, json={"error": "x"})
        if name == "file":
            index = int(path.rsplit("/", 1)[1][:4])
            tail = int(request.headers["range"].removeprefix("bytes=-"))
            return httpx.Response(206, content=self._footer_file(self.schemas[index])[-tail:])
        raise AssertionError(f"unexpected request {request.url}")


FAST = Limits(request_timeout_s=0.5, audit_deadline_s=12, cooldown_s=0.01, queue_s=1, row_calls_per_minute=1000)


@pytest.fixture
def hub() -> FakeHub:
    return FakeHub()


@pytest.fixture
def audit(hub):
    async def run(dataset: str | None = None, limits: Limits = FAST, **kw) -> dict[str, Any]:
        client = HubClient(limits, transport=httpx.MockTransport(hub))
        try:
            return await run_audit(client, parse_dataset_ref(dataset or hub.id, **kw))
        finally:
            await client.aclose()
    return run


def check(report: dict[str, Any], check_id: str) -> dict[str, Any]:
    return next(c for c in report["checks"] if c["id"] == check_id)


def dumps(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False)
