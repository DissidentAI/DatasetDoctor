import pytest

from datasetdoctor.ids import InvalidDatasetRef, parse_dataset_ref


@pytest.mark.parametrize(("text", "expected"), [
    ("scikit-learn/iris", ("scikit-learn/iris", None, None)),
    ("  scikit-learn/iris/ ", ("scikit-learn/iris", None, None)),
    ("datasets/scikit-learn/iris", ("scikit-learn/iris", None, None)),
    ("imdb", ("imdb", None, None)),
    ("https://huggingface.co/datasets/scikit-learn/iris", ("scikit-learn/iris", None, None)),
    ("huggingface.co/datasets/scikit-learn/iris/", ("scikit-learn/iris", None, None)),
    ("https://hf.co/datasets/scikit-learn/iris?x=1#y", ("scikit-learn/iris", None, None)),
    ("https://huggingface.co/datasets/a/b/tree/main/data", ("a/b", None, None)),
    ("https://huggingface.co/datasets/imdb/tree/main", ("imdb", None, None)),
    ("https://huggingface.co/datasets/a/b/viewer/en/test?row=3", ("a/b", "en", "test")),
    ("https://huggingface.co/datasets/DissidentAI/OHLCV-1m-PARQUET_1992_2026_MARKET_DATA/",
     ("DissidentAI/OHLCV-1m-PARQUET_1992_2026_MARKET_DATA", None, None)),
])
def test_accepts(text, expected):
    ref = parse_dataset_ref(text)
    assert (ref.id, ref.config, ref.split) == expected


@pytest.mark.parametrize(("text", "code"), [
    ("", "empty"),
    ("https://example.com/datasets/a/b", "not_huggingface"),
    ("https://huggingface.co.evil.com/datasets/a/b", "not_huggingface"),
    ("https://evil.com/huggingface.co/datasets/a/b", "not_huggingface"),
    ("http://169.254.169.254/datasets/a/b", "not_huggingface"),
    ("https://user:pw@huggingface.co/datasets/a/b", "invalid_url"),
    ("https://huggingface.co:8443/datasets/a/b", "invalid_url"),
    ("file:///etc/passwd", "invalid_url"),
    ("javascript:alert(1)", "invalid_url"),
    ("https://huggingface.co/gpt2", "not_a_dataset"),
    ("https://huggingface.co/datasets", "not_a_dataset"),
    ("https://huggingface.co/datasets/%2e%2e/%2e%2e", "invalid_id"),
    ("a/b/c", "invalid_id"),
    ("../secrets", "invalid_id"),
    ("a/b?x=1", "invalid_id"),
    ("a b/c", "invalid_id"),
    ("a/b--c", "invalid_id"),
    ("données/été", "invalid_id"),
    ("a/" + "b" * 97, "invalid_id"),
    ("x" * 700, "invalid_id"),
])
def test_rejects(text, code):
    with pytest.raises(InvalidDatasetRef) as error:
        parse_dataset_ref(text)
    assert error.value.code == code


def test_rejects_control_characters_in_split():
    with pytest.raises(InvalidDatasetRef):
        parse_dataset_ref("a/b", split="train\r\nHost: x")
