"""Individual rules, on small hand-made evidence."""

import time

import pytest
from conftest import value

from datasetdoctor.checks import market, sample, stats
from datasetdoctor.checks.docs import analyse_readme, declared_license
from datasetdoctor.hub import Fetch
from datasetdoctor.model import Evidence, SampleRow, make_column


def evidence(features, rows, **kw):
    return Evidence("a/b", columns=[make_column(n, t) for n, t in features.items()],
                    rows=[SampleRow(i, r) for i, r in enumerate(rows)], sample_state="ok", **kw)


def results(module, ev):
    return {c.id: c for c in module.run(ev)}


OHLCV = {"timestamp": value("timestamp[ns]"), "open": value("float64"), "high": value("float64"),
         "low": value("float64"), "close": value("float64"), "volume": value("float64"), "ticker": value("string")}


def bar(minute=0, o=10.0, h=12.0, l=9.0, c=11.0, v=5.0, ticker="A"):  # noqa: E741
    return {"timestamp": f"2020-01-01T00:{minute:02}:00Z", "open": o, "high": h, "low": l, "close": c, "volume": v, "ticker": ticker}


def test_ohlcv_valid_bars():
    found = results(market, evidence(OHLCV, [bar(i) for i in range(5)]))
    assert {found[i].status for i in ("market.range", "market.positive", "market.volume", "market.keys", "market.order")} == {"pass"}
    assert found["market.beyond"].status == "not_checked"


@pytest.mark.parametrize(("bad", "check_id"), [
    (dict(h=10.5), "market.range"), (dict(l=10.5), "market.range"), (dict(h=8.0), "market.range"),
    (dict(l=0.0), "market.positive"), (dict(v=-1.0), "market.volume"),
])
def test_ohlcv_broken_bar(bad, check_id):
    found = results(market, evidence(OHLCV, [bar(0), bar(1, **bad)]))
    assert (found[check_id].status, found[check_id].rows) == ("warning", [1])


def test_ohlcv_float_noise_is_not_an_error():
    found = results(market, evidence(OHLCV, [bar(h=11.0 * (1 - 1e-12), c=11.0)]))
    assert found["market.range"].status == "pass"


def test_ohlcv_repeated_and_unordered_bars():
    found = results(market, evidence(OHLCV, [bar(3), bar(1), bar(1), bar(0, ticker="B")]))
    assert found["market.keys"].rows == [2]
    assert found["market.order"].rows == [1]


def test_ohlcv_rules_only_run_on_ohlcv_tables():
    assert market.run(evidence({"open": value("string"), "high": value("float64")}, [{"open": "9h", "high": 1.0}])) == []


def test_exact_duplicates():
    found = results(sample, evidence({"a": value("int64")}, [{"a": 1}, {"a": 2}, {"a": 1}]))
    assert (found["sample.duplicates"].params["count"], found["sample.duplicates"].rows) == (1, [2])


def test_image_rows_are_not_called_duplicates():
    features = {"image": {"_type": "Image"}, "label": {"_type": "ClassLabel", "names": ["x", "y"]}}
    rows = [{"image": {"src": f"https://signed/{i}"}, "label": 0} for i in range(5)]
    assert results(sample, evidence(features, rows))["sample.duplicates"].status == "not_checked"


def test_truncated_rows_are_left_out_of_duplicates():
    ev = evidence({"t": value("string")}, [{"t": "same start"}, {"t": "same start"}])
    for r in ev.rows:
        r.truncated = ("t",)
    assert results(sample, ev)["sample.duplicates"].status == "not_checked"


def test_types_and_class_labels():
    features = {"n": value("int32"), "y": {"_type": "ClassLabel", "names": ["a", "b"]}, "b": value("bool")}
    rows = [{"n": 1, "y": 0, "b": True}, {"n": "1", "y": 7, "b": None}, {"n": True, "y": -1, "b": False}]
    found = results(sample, evidence(features, rows))["sample.types"]
    assert found.params["count"] == 3 and set(found.columns) == {"n", "y"}


def test_numbers_as_text_but_not_zip_codes():
    rows = [{"price": f"{i}.5", "zip": f"0{i:04}", "mix": str(i) if i % 2 else f"A{i}", "word": "hello"} for i in range(40)]
    found = results(sample, evidence({k: value("string") for k in rows[0]}, rows))["sample.mixed"]
    assert (found.variant, found.params["names"], found.columns) == ("mixed", ["mix"], ["mix", "price"])


def test_placeholders_but_not_tickers():
    rows = [{"job": "?"}, {"job": " N/A "}, {"job": ""}, {"job": "nurse"}]
    found = results(sample, evidence({"job": value("string")}, rows))["sample.placeholders"]
    assert found.params["count"] == 3 and "(empty)" in found.params["tokens"]
    assert results(sample, evidence(OHLCV, [bar(ticker="NA")]))["sample.placeholders"].status == "not_checked"


@pytest.mark.parametrize(("text", "broken"), [
    ("CafÃ© crÃ¨me", True), ("itâ€™s", True), ("lost \ufffd char", True),
    ("Café crème, it’s fine", False), ("São Paulo, Ångström, Âge", False),
])
def test_encoding(text, broken):
    found = results(sample, evidence({"t": value("string")}, [{"t": text}]))["sample.encoding"]
    assert (found.status == "warning") is broken


def stat(name, kind, **s):
    return {"column_name": name, "column_type": kind, "column_statistics": {"nan_count": 0, "nan_proportion": 0.0, **s}}


def test_statistics_rules():
    data = {"num_examples": 1000, "partial": False, "statistics": [
        stat("empty", "float", nan_proportion=1.0), stat("holes", "float", nan_proportion=0.4, min=0.0, max=1.0),
        stat("same", "int", min=3, max=3), stat("capped", "int", min=0, max=99999),
        stat("label", "class_label", frequencies={"a": 990, "b": 10}, no_label_count=0),
    ]}
    found = results(stats, evidence({}, [], statistics=Fetch("ok", data)))
    assert found["completeness.missing"].variant == "empty"
    assert found["completeness.constant"].columns == ["same"]
    assert found["completeness.bounds"].columns == ["capped"]
    assert found["completeness.labels"].params["ratio"] == 99


@pytest.mark.parametrize(("number", "expected"), [
    (9999.0, True), (99999, True), (-999, True), (-99, True), (99, False), (999, False), (9998, False), (0, False), (9999.5, False),
])
def test_sentinels(number, expected):
    assert stats.looks_like_sentinel(number) is expected


def test_readme_template_is_not_documentation():
    readme = analyse_readme("# X\n### Source Data\n[More Information Needed]\n### Data Collection and Processing\n[More Information Needed](https://x)\n")
    assert readme["template_gaps"] == 2
    assert not readme["provenance"] and not readme["method"]


def test_readme_license_variants():
    assert declared_license({"cardData": {"license": ["mit", "apache-2.0"]}}) == ["mit", "apache-2.0"]
    assert declared_license({"cardData": {"license": "other", "license_name": "custom-v1"}}) == ["custom-v1"]
    assert declared_license({"tags": ["license:cc0-1.0"]}) == ["cc0-1.0"]
    assert declared_license({}) == []


def test_long_unbroken_text_stays_fast():
    """Regression: an unbounded email pattern once took minutes on this input."""
    cells = ["x" * 200_000, "a.b-c" * 40_000, "@" * 100_000, "a@" * 100_000, "a@b." * 50_000, "Ã" * 100_000]
    started = time.perf_counter()
    results(sample, evidence({"t": value("string")}, [{"t": c} for c in cells]))
    assert time.perf_counter() - started < 2


@pytest.mark.parametrize("chunk", [
    "<!--", "```\n~~~\n", "[More Information Needed](", "# " + " " * 500 + "\n", "# how the " * 5, "collected " * 3,
    "#" * 6 + " a\n", "data source ",
])
def test_hostile_readme_stays_fast(chunk):
    started = time.perf_counter()
    analyse_readme(chunk * (400_000 // len(chunk)))
    assert time.perf_counter() - started < 2


def test_readme_sections_and_code():
    text = "---\nlicense: mit\n---\n<!-- Source: hidden -->\n# T\n## Curation\n### Why\nBecause nobody had done it before us.\n```py\n# Method\nload_dataset('x')\n```\n"
    readme = analyse_readme(text)
    assert readme["provenance"] and readme["usage"] and "hidden" not in readme["body"]
