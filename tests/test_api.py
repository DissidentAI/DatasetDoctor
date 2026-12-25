import io
import json

import httpx
import pytest
from conftest import FAST
from fastapi.testclient import TestClient
from PIL import Image

from datasetdoctor.api import create_app
from datasetdoctor.hub import HubClient
from datasetdoctor.service import AuditService, RateLimiter


@pytest.fixture
def web(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<head><!--dd:meta--></head>", "utf-8")
    (tmp_path / "assets" / "app.js").write_text("1", "utf-8")
    (tmp_path.parent / "secret.txt").write_text("secret", "utf-8")
    return tmp_path


@pytest.fixture
def client(hub, web):
    service = AuditService(HubClient(FAST, transport=httpx.MockTransport(hub)), limiter=RateLimiter(per_client=3))
    with TestClient(create_app(service, web_dir=web, warm=False)) as test_client:
        yield test_client


def test_audit_is_cached_and_refreshable(client, hub):
    first = client.get("/api/audit", params={"dataset": "acme/demo"})
    assert first.status_code == 200
    seen = len(hub.requests)
    again = client.get("/api/audit", params={"dataset": "https://huggingface.co/datasets/acme/demo", "lang": "fr"})
    assert len(hub.requests) == seen and again.json()["lang"] == "fr"
    client.get("/api/audit", params={"dataset": "acme/demo", "refresh": True})
    assert len(hub.requests) > seen


def test_errors_are_explicit(client, hub):
    assert client.get("/api/audit", params={"dataset": "https://evil.com/x"}).json() == {"error": "not_huggingface"}
    hub.override["hub"] = httpx.Response(401)
    response = client.get("/api/audit", params={"dataset": "acme/secret"})
    assert (response.status_code, response.json()) == (404, {"error": "not_found_or_private"})


def test_fresh_audits_are_rate_limited_but_cache_is_not(client):
    for _ in range(3):
        assert client.get("/api/audit", params={"dataset": "acme/demo", "refresh": True}).status_code == 200
    assert client.get("/api/audit", params={"dataset": "acme/demo", "refresh": True}).status_code == 429
    assert client.get("/api/audit", params={"dataset": "acme/demo"}).status_code == 200


def test_a_throttled_rerun_does_not_replace_a_complete_report(client, hub):
    query = {"dataset": "acme/demo"}
    assert client.get("/api/audit", params=query).json()["coverage"]["sampled_rows"] == 1000
    hub.override["rows"] = httpx.Response(429)
    assert client.get("/api/audit", params={**query, "refresh": True}).json()["coverage"]["sampled_rows"] == 1000
    hub.hub["sha"] = "new-revision"
    fresh = client.get("/api/audit", params={**query, "refresh": True}).json()
    assert "rate_limited" in fresh["degraded"] and fresh["coverage"]["sampled_rows"] == 0


def test_stream_reports_real_progress(client):
    lines = client.get("/api/audit/stream", params={"dataset": "acme/demo"}).text.split("\n\n")
    events = [json.loads(line.removeprefix("data: ")) for line in lines if line]
    kinds = [e["type"] for e in events]
    assert kinds[-1] == "report" and kinds.count("window") == 10 and "size" in kinds
    totals = [e["total_bytes"] for e in events if e["type"] == "step"]
    assert totals == sorted(totals)


def test_reports_are_compressed_but_progress_is_not(client):
    headers = {"accept-encoding": "gzip"}
    query = {"dataset": "acme/demo"}
    assert client.get("/api/audit", params=query, headers=headers).headers["content-encoding"] == "gzip"
    assert "content-encoding" not in client.get("/api/audit/stream", params=query, headers=headers).headers


def test_stream_reports_errors(client, hub):
    hub.override["hub"] = httpx.Response(404)
    body = client.get("/api/audit/stream", params={"dataset": "acme/none"}).text
    assert json.loads(body.strip().split("data: ")[-1]) == {"type": "error", "error": "not_found_or_private"}


def test_exports(client):
    query = {"dataset": "acme/demo"}
    data = client.get("/api/report.json", params=query)
    assert data.json()["schema_version"] == 1 and "attachment" in data.headers["content-disposition"]
    text = client.get("/api/report.md", params={**query, "lang": "fr"}).text
    assert text.startswith("# Rapport DatasetDoctor: acme/demo")
    for lang in ("en", "fr"):
        card = client.get("/api/card.png", params={**query, "lang": lang})
        assert Image.open(io.BytesIO(card.content)).size == (2400, 1260)


def test_markdown_cannot_be_broken_by_column_names(client, hub):
    evil = "a|b<script>\n[x](http://evil)"
    hub.features[evil] = {"dtype": "string", "_type": "Value"}
    hub.make_row = lambda i: {"id": i, "city": "c", "score": 1.0, evil: "?"}
    text = client.get("/api/report.md", params={"dataset": "acme/demo"}).text
    assert "<script>" not in text and "[x](http" not in text


def test_link_preview_is_escaped(client):
    page = client.get("/", params={"dataset": "acme/demo", "config": '"><script>alert(1)</script>'}).text
    assert "<script>" not in page and "/api/card.png?dataset=acme%2Fdemo" in page
    assert "/og.png" in client.get("/", params={"dataset": "https://evil.com"}).text


def test_static_files_cannot_escape_the_web_folder(client):
    assert client.get("/assets/app.js").status_code == 200
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt", "/nope"):
        assert client.get(path).status_code == 404


def test_examples_show_no_figures_before_an_audit(client):
    assert all(e["summary"] is None for e in client.get("/api/examples").json())


def test_examples_keep_their_last_real_result(client, monkeypatch):
    service = client.app.state.service
    monkeypatch.setattr("datasetdoctor.api.EXAMPLES", ("acme/demo",))
    client.get("/api/audit", params={"dataset": "acme/demo"})
    for key, (_, report) in list(service._cache.items()):
        service._cache[key] = (0, report)  # long expired
    assert client.get("/api/examples").json()[0]["summary"]["coverage"]["sampled_rows"] == 1000
