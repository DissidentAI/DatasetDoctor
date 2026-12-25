"""End-to-end audits against the fake Hub."""

import asyncio

import httpx
import pyarrow as pa
import pytest
from conftest import FAST, check, dumps

from datasetdoctor.audit import AuditError, plan_windows
from datasetdoctor.i18n import MESSAGES, TITLES, localize
from datasetdoctor.limits import Limits

BIG = 7_686_275_524


async def test_healthy_dataset(audit):
    report = await audit()
    assert report["coverage"]["sampled_rows"] == 1000
    assert not report["coverage"]["full_read"]
    assert report["tally"]["warning"] == 0
    assert {check(report, i)["status"] for i in ("docs.license", "docs.provenance", "docs.method", "docs.usage")} == {"pass"}


async def test_no_overall_score_anywhere(audit):
    text = dumps(localize(await audit(), "en")).lower()
    assert '"score":' not in text and "ready for training" not in text


async def test_huge_dataset_reads_almost_nothing(hub, audit):
    hub.total = BIG
    report = await audit()
    cov = report["coverage"]
    starts = [w["start"] for w in cov["windows"]]
    assert starts[0] == 0 and starts[-1] == BIG - 100 and len(starts) == 10
    assert cov["sampled_rows"] == 1000
    assert 50_000 < cov["bytes_read"] < 300_000 and cov["requests"] <= FAST.max_requests
    ranged = [r for r in hub.requests if r.url.path.endswith(".parquet")]
    assert ranged and all(r.headers["range"].startswith("bytes=-") for r in ranged)


async def test_byte_budget_is_enforced(hub, audit):
    hub.total = BIG
    hub.make_row = lambda i: {"id": i, "city": "x" * 20_000, "score": 1.0}
    limits = Limits(request_timeout_s=2, audit_deadline_s=12, max_bytes=6_000_000)
    report = await audit(limits=limits)
    assert report["coverage"]["bytes_read"] <= limits.max_bytes
    assert 100 < report["coverage"]["sampled_rows"] < 1000  # windows shrank instead of overspending


async def test_server_ignoring_range_is_cut_off(hub, audit):
    hub.override["file"] = httpx.Response(200, content=b"x" * 3_000_000)
    report = await audit()
    assert check(report, "structure.footers")["variant"] == "limit"


async def test_small_dataset_is_read_in_full(hub, audit):
    hub.total = 150
    report = await audit()
    assert report["coverage"]["full_read"] and report["coverage"]["sampled_rows"] == 150
    assert check(localize(report, "en"), "sample.duplicates")["basis"] == "All 150 rows"


async def test_empty_dataset(hub, audit):
    hub.total = 0
    report = await audit()
    assert check(report, "sample.duplicates")["variant"] == "no_rows"
    assert check(report, "sample.duplicates")["status"] == "not_checked"
    assert report["coverage"]["sampled_rows"] == 0


@pytest.mark.parametrize("status", [401, 404])
async def test_missing_or_private(hub, audit, status):
    hub.override["hub"] = httpx.Response(status, json={"error": "Invalid username or password."})
    with pytest.raises(AuditError) as error:
        await audit()
    assert error.value.code == "not_found_or_private"
    assert len(hub.requests) == 1


async def test_private_flag_is_refused(hub, audit):
    hub.hub["private"] = True
    with pytest.raises(AuditError):
        await audit()


async def test_gated_dataset_reads_only_public_metadata(hub, audit):
    hub.hub["gated"] = "auto"
    hub.override["readme"] = httpx.Response(401)
    report = await audit()
    assert check(report, "access.public")["variant"] == "gated"
    assert not any(r.url.host.startswith("datasets-server") for r in hub.requests)
    assert report["tally"]["pass"] <= 1 and report["coverage"]["sampled_rows"] == 0
    unread = [c for c in report["checks"] if c["status"] == "not_checked"]
    assert len(unread) > 15 and {c["variant"] for c in unread} == {"gated"}  # never blamed on Hugging Face


async def test_statistics_unavailable(audit):
    report = await audit()
    missing = check(report, "completeness.missing")
    assert (missing["status"], missing["variant"]) == ("not_checked", "unavailable")
    assert report["statistics"]["columns"] == []


async def test_statistics_pending(hub, audit):
    hub.override["statistics"] = httpx.Response(500, headers={"x-error-code": "ResponseNotReady"}, json={})
    assert check(await audit(), "completeness.missing")["variant"] == "pending"


async def test_timeout_is_an_error_not_a_pass(hub, audit):
    original = hub.answer

    async def answer(request):
        if request.url.path == "/statistics":
            await asyncio.sleep(5)
        return await original(request)
    hub.answer = answer
    report = await audit()
    result = check(report, "completeness.missing")
    assert (result["status"], result["params"]) == ("error", {"reason": "timeout"})
    assert report["degraded"] == ["timeout"]
    assert check(report, "sample.duplicates")["status"] == "pass"  # the rest still works


async def test_hub_timeout_stops_the_audit(hub, audit):
    hub.override["hub"] = httpx.ReadTimeout("slow")
    with pytest.raises(AuditError) as error:
        await audit()
    assert error.value.code == "hub_timeout"


async def test_rate_limit_mid_audit(hub, audit):
    hub.override["rows"] = lambda r: None if "offset=0" in str(r.url) else httpx.Response(429)
    report = await audit()
    assert report["coverage"]["sampled_rows"] == 100
    assert report["degraded"] == ["rate_limited"]
    assert [w["state"] for w in report["coverage"]["windows"]].count("rate_limited") == 9


async def test_short_rate_limit_is_recovered(hub, audit):
    refused = []

    def once(request):
        offset = request.url.params["offset"]
        if offset in refused or offset == "0":
            return None
        refused.append(offset)
        return httpx.Response(429)
    hub.override["rows"] = once
    report = await audit()
    assert len(refused) == 9 and report["coverage"]["sampled_rows"] == 1000
    assert report["degraded"] == [] and len(report["coverage"]["windows"]) == 10
    assert report["coverage"]["requests"] <= FAST.max_requests


async def test_rows_and_preview_down(hub, audit):
    hub.override["rows"] = httpx.Response(500)
    report = await audit()
    assert check(report, "sample.types")["status"] == "error"
    assert check(report, "structure.schema")["status"] == "pass"  # schema still comes from /info


async def test_no_license(hub, audit):
    hub.hub = {}
    hub.readme = "# Demo\nJust a table of numbers."
    result = check(localize(await audit(), "en"), "docs.license")
    assert (result["status"], result["variant"]) == ("warning", "missing")
    assert "violation" not in result["finding"] and "illegal" not in result["finding"]


async def test_no_readme(hub, audit):
    hub.readme = None
    report = await audit()
    assert check(report, "docs.readme")["variant"] == "missing"
    assert check(report, "docs.usage")["variant"] == "no_readme"
    assert check(report, "docs.license")["status"] == "pass"


async def test_partial_viewer_coverage_is_announced(hub, audit):
    hub.partial, hub.size_split = True, {"estimated_num_rows": 90_000}
    report = await audit()
    assert check(report, "access.viewer")["variant"] == "partial"
    assert report["size"]["rows"] == 90_000 and report["size"]["viewer_rows"] == 5000
    assert not report["coverage"]["full_read"]


async def test_schema_drift_between_files(hub, audit):
    hub.schemas = [pa.schema([("id", pa.int64())]), pa.schema([("id", pa.string())])]
    result = check(await audit(), "structure.footers")
    assert (result["variant"], result["columns"]) == ("drift", ["id"])


async def test_unknown_config_or_split(audit):
    with pytest.raises(AuditError, match="unknown_config"):
        await audit(config="nope")
    with pytest.raises(AuditError, match="unknown_split"):
        await audit(split="nope")


async def test_redirects_cannot_leave_hugging_face(hub, audit):
    hub.override["file"] = httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})
    report = await audit()
    assert check(report, "structure.footers")["status"] == "error"
    assert {r.url.host for r in hub.requests} <= {"huggingface.co", "datasets-server.huggingface.co"}


async def test_no_credentials_are_sent(hub, audit, monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_secret")
    await audit()
    assert not any("authorization" in r.headers or "cookie" in r.headers for r in hub.requests)


async def test_email_values_never_reach_the_report(hub, audit):
    hub.make_row = lambda i: {"id": i, "city": f"write to person{i}@example.org", "score": 1.0}
    report = localize(await audit(), "en")
    assert check(report, "sample.emails")["params"]["count"] == 1000
    assert "example.org" not in dumps(report)


async def test_every_message_exists_in_both_languages():
    assert MESSAGES["en"].keys() == MESSAGES["fr"].keys()
    assert TITLES["en"].keys() == TITLES["fr"].keys()
    for lang in ("en", "fr"):
        for key, (_, advice) in MESSAGES["en"].items():
            assert (MESSAGES[lang][key][1] is None) == (advice is None), key


@pytest.mark.parametrize("total", [1, 99, 100, 101, 999, 1000, 1001, 32_561, BIG])
def test_windows_stay_in_bounds(total):
    windows = plan_windows(total, 10, 100)
    assert len(windows) <= 10
    assert all(w.start >= 0 and w.length > 0 and w.start + w.length <= total for w in windows)
    covered = {i for w in windows for i in range(w.start, w.start + w.length)}
    assert len(covered) == min(total, 1000)


