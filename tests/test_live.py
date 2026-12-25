"""Real calls to the public Hugging Face API. Run with: pytest -m live"""

import pytest

from datasetdoctor.audit import AuditError, run_audit
from datasetdoctor.hub import HubClient
from datasetdoctor.ids import parse_dataset_ref
from datasetdoctor.limits import DEFAULT_LIMITS

pytestmark = pytest.mark.live
OHLCV = "https://huggingface.co/datasets/DissidentAI/OHLCV-1m-PARQUET_1992_2026_MARKET_DATA/"


async def live(dataset: str):
    client = HubClient()
    try:
        return await run_audit(client, parse_dataset_ref(dataset))
    finally:
        await client.aclose()


async def test_billion_row_dataset_is_not_downloaded():
    report = await live(OHLCV)
    assert report["size"]["rows"] > 7_000_000_000
    assert report["size"]["dataset_bytes"] > 80_000_000_000
    assert report["coverage"]["bytes_read"] < 2_000_000
    assert report["coverage"]["requests"] <= DEFAULT_LIMITS.max_requests
    assert report["ohlcv"]["close"] == "close"


async def test_small_non_financial_dataset():
    report = await live("scikit-learn/adult-census-income")
    assert report["size"]["rows"] == 32_561 and report["ohlcv"] is None
    placeholders = next(c for c in report["checks"] if c["id"] == "sample.placeholders")
    assert placeholders["status"] == "warning" and "?" in placeholders["params"]["tokens"]
    assert report["coverage"]["bytes_read"] < 2_000_000


async def test_gated_dataset():
    report = await live("bigcode/the-stack")
    assert report["dataset"]["gated"] and report["coverage"]["sampled_rows"] == 0


async def test_missing_dataset():
    with pytest.raises(AuditError, match="not_found_or_private"):
        await live("nobody-xyz/does-not-exist-123")
