"""Turn user input into a validated Hugging Face dataset reference.

This is the only door into the application. Nothing the user types is ever used
as a URL: we extract an identifier, validate it, and build our own URLs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

HF_HOSTS = {"huggingface.co", "www.huggingface.co", "hf.co"}

# Same shape as huggingface_hub's own repo id rule, restricted to ASCII.
_PART = re.compile(r"^[A-Za-z0-9_](?:[A-Za-z0-9._-]{0,94}[A-Za-z0-9_])?$")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_SUBPAGES = {
    "tree", "viewer", "blob", "resolve", "raw", "discussions", "settings",
    "commits", "commit", "embed", "edit", "sql-console",
}


class InvalidDatasetRef(ValueError):
    """`code` is stable and is translated by the interface."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class DatasetRef:
    id: str
    config: str | None = None
    split: str | None = None

    @property
    def url(self) -> str:
        return f"https://huggingface.co/datasets/{self.id}"


def _valid_part(part: str) -> bool:
    return bool(_PART.match(part)) and "--" not in part and ".." not in part and not part.endswith(".git")


def clean_name(value: str | None) -> str | None:
    """Config and split names are free text on the Hub: bound them, reject control characters."""
    if value is None or value == "":
        return None
    if len(value) > 200 or any(ord(c) < 32 for c in value):
        raise InvalidDatasetRef("invalid_selection")
    return value


def parse_dataset_ref(text: str, config: str | None = None, split: str | None = None) -> DatasetRef:
    text = (text or "").strip()
    if not text:
        raise InvalidDatasetRef("empty")
    if len(text) > 600:
        raise InvalidDatasetRef("invalid_id")

    config, split = clean_name(config), clean_name(split)
    lowered = text.lower()
    looks_like_url = bool(_SCHEME.match(text)) or any(lowered.startswith(h + "/") for h in HF_HOSTS)

    if not looks_like_url:
        parts = text.removeprefix("datasets/").strip("/").split("/")
        if len(parts) > 2 or not all(_valid_part(p) for p in parts):
            raise InvalidDatasetRef("invalid_id")
        return DatasetRef("/".join(parts), config, split)

    if not _SCHEME.match(text):
        text = "https://" + text
    try:
        url = urlsplit(text)
        port = url.port
    except ValueError:
        raise InvalidDatasetRef("invalid_url") from None
    if url.scheme not in {"http", "https"} or url.username or url.password or port not in {None, 80, 443}:
        raise InvalidDatasetRef("invalid_url")
    if (url.hostname or "") not in HF_HOSTS:
        raise InvalidDatasetRef("not_huggingface")

    segments = [unquote(s) for s in url.path.split("/") if s]
    if not segments or segments[0] != "datasets" or len(segments) < 2:
        raise InvalidDatasetRef("not_a_dataset")
    segments = segments[1:]
    # Legacy datasets have no owner: /datasets/imdb/tree/main
    legacy = len(segments) == 1 or segments[1] in _SUBPAGES
    id_parts, rest = (segments[:1], segments[1:]) if legacy else (segments[:2], segments[2:])
    if not all(_valid_part(p) for p in id_parts):
        raise InvalidDatasetRef("invalid_id")
    if rest and rest[0] == "viewer":
        config = config or clean_name(rest[1] if len(rest) > 1 else None)
        split = split or clean_name(rest[2] if len(rest) > 2 else None)
    return DatasetRef("/".join(id_parts), config, split)
