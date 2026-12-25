"""Rows read straight from Parquet, and the pace shared by all audits."""

from datetime import datetime, timedelta, timezone

import httpx
import pyarrow as pa
import pytest
from conftest import FAST, check, value

from datasetdoctor.audit import run_audit
from datasetdoctor.hub import HubClient, Pace
from datasetdoctor.ids import parse_dataset_ref
from datasetdoctor.limits import Limits
from datasetdoctor.rowgroups import _Slice, plain

ARROW = pa.schema([("id", pa.int64()), ("city", pa.string()), ("score", pa.float64())])
API_ONLY = Limits(**{**FAST.__dict__, "direct_bytes": 0})


def paths(hub):
    return [r.url.path for r in hub.requests]


async def test_both_paths_read_exactly_the_same_rows(hub, audit):
    hub.make_row = lambda i: {"id": i % 700, "city": "?" if i % 9 == 0 else f"City {i % 50}", "score": None if i % 11 == 0 else i / 7}
    through_api = await audit()
    hub.arrow = ARROW
    direct = await audit()
    assert paths(hub).count("/rows") == 10  # all from the first audit
    assert [(c["id"], c["variant"], c["params"], c["rows"]) for c in through_api["checks"] if c["group"] == "sample"] \
        == [(c["id"], c["variant"], c["params"], c["rows"]) for c in direct["checks"] if c["group"] == "sample"]
    assert [(w["start"], w["rows"]) for w in through_api["coverage"]["windows"]] \
        == [(w["start"], w["rows"]) for w in direct["coverage"]["windows"]]


async def test_rows_come_from_the_file_when_the_api_refuses(hub, audit):
    hub.arrow = ARROW
    hub.override["rows"] = httpx.Response(429)
    report = await audit(limits=API_ONLY)
    assert report["coverage"]["sampled_rows"] == 1000 and report["degraded"] == []
    assert paths(hub).count("/rows") == 1


async def test_no_waiting_when_the_api_is_on_pause(hub):
    hub.arrow = ARROW
    client = HubClient(Limits(**{**API_ONLY.__dict__, "cooldown_s": 30}), transport=httpx.MockTransport(hub))
    client.pace.refused()
    report = await run_audit(client, parse_dataset_ref(hub.id))
    await client.aclose()
    assert report["coverage"]["sampled_rows"] == 1000 and "/rows" not in paths(hub)


async def test_rows_come_from_the_api_when_the_file_is_unreachable(hub, audit):
    hub.arrow = ARROW
    hub.override["file"] = lambda r: httpx.Response(503) if not r.headers["range"].startswith("bytes=-") else None
    report = await audit()
    assert report["coverage"]["sampled_rows"] == 1000 and report["degraded"] == []


async def test_damaged_file_never_becomes_data(hub, audit):
    hub.arrow = ARROW

    def damaged(request):
        if request.headers["range"].startswith("bytes=-"):
            return None
        low, high = map(int, request.headers["range"].removeprefix("bytes=").split("-"))
        return httpx.Response(206, content=b"\x07" * (high - low + 1))
    hub.override["file"] = damaged
    hub.override["rows"] = httpx.Response(429)
    report = await audit()
    assert report["coverage"]["sampled_rows"] == 0 and "rate_limited" in report["degraded"]


async def test_small_split_is_read_in_full_from_the_file(hub, audit):
    hub.arrow, hub.total = ARROW, 640
    report = await audit()
    assert report["coverage"]["full_read"] and "/rows" not in paths(hub)


async def test_market_data_with_nanosecond_timestamps(hub, audit):
    start = datetime(2020, 1, 1, tzinfo=timezone.utc)
    hub.features = {"timestamp": value("timestamp[ns, tz=UTC]"), "ticker": value("string"),
                    **{k: value("float64") for k in ("open", "high", "low", "close", "volume")}}
    hub.make_row = lambda i: {"timestamp": start + timedelta(minutes=i), "ticker": "A", "open": 2.0, "high": 3.0,
                              "low": 1.0, "close": 2.5, "volume": 0.0}
    hub.arrow = pa.schema([("timestamp", pa.timestamp("ns", "UTC")), ("ticker", pa.string()),
                           *((k, pa.float64()) for k in ("open", "high", "low", "close", "volume"))])
    report = await audit()
    assert "/rows" not in paths(hub)
    assert {check(report, i)["status"] for i in ("market.range", "market.keys", "market.order", "sample.types")} == {"pass"}


async def test_images_are_never_downloaded(hub, audit):
    hub.arrow = ARROW
    hub.features["photo"] = {"_type": "Image"}
    await audit()
    assert paths(hub).count("/rows") == 10
    assert all(r.headers["range"].startswith("bytes=-") for r in hub.requests if r.url.path.endswith(".parquet"))


async def test_mismatched_row_counts_are_not_trusted(hub, audit):
    hub.arrow, hub.size_split = ARROW, {"num_rows": 4000}
    await audit()
    assert "/rows" in paths(hub)


def test_unknown_bytes_are_an_error_not_zeros():
    part = _Slice(b"abcdef", 100)
    part.seek(102)
    assert part.read(3) == b"cde"
    for position in (0, 104):
        part.seek(position)
        with pytest.raises(OSError):
            part.read(4)


def test_values_look_like_the_row_api():
    assert plain(float("nan")) is None and plain({"a": [b"\x01", datetime(2020, 1, 2)]}) == {"a": ["01", "2020-01-02T00:00:00"]}


def test_pace(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("datasetdoctor.hub.time.monotonic", lambda: now[0])
    pace = Pace(per_minute=2, cooldown_s=4)
    pace.take()
    pace.take()
    assert pace.delay() == 60
    now[0] += 61
    assert pace.delay() == 0
    pace.refused()
    pace.refused()  # same burst: counted once
    assert pace.delay() == 4
    now[0] += 5
    pace.refused()
    assert pace.delay() == 8
    now[0] += 9
    pace.accepted()
    pace.refused()
    assert pace.delay() == 4
