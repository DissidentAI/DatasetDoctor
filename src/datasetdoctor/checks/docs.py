"""Documentation checks: does the dataset card tell a stranger what they need to know?

Section detection is a keyword heuristic (English and French). It reports what is
absent from the card. It never draws a legal conclusion.
"""

from __future__ import annotations

import re
from typing import Any

from ..model import Check, Evidence, unread

IDS = ("docs.readme", "docs.license", "docs.provenance", "docs.method", "docs.usage", "docs.columns")

# READMEs come from strangers. Parsing is line by line and every pattern is bounded, so that no
# input can make it slow.
MAX_README_CHARS = 200_000
_HEADING = re.compile(r"(#{1,6})[ \t]+(\S.*)")
_TEMPLATE = re.compile(r"\[(?:more information needed|needs more information)\](?:\([^)\n]{0,200}\))?", re.I)

_PROVENANCE_H = re.compile(r"\b(sources?|provenance|origins?|data collection|collection|curation|acquisition|collecte)\b", re.I)
_PROVENANCE_T = re.compile(
    r"\b(?:collected|scraped|sourced|crawled|downloaded|extracted|obtained|derived|gathered|compiled|retrieved|taken|exported"
    r")\s+(?:\w+\s+){0,3}?(?:from|via|using)\b"
    r"|\b(?:data|original)\s+sources?\b|\bsource\s*:\s*\S"
    r"|\b(?:collectées?|extraites?|issues?|proviennent|provenant|récupérées?)\s+(?:de|du|des|depuis)\b",
    re.I,
)
_METHOD_H = re.compile(
    r"\b(method(?:ology|s)?|pre-?processing|processing|processed|cleaning|preparation|construction|creation|curation|annotations?|"
    r"annotation process|pipeline|filtering|how (?:it|this|the)\b.{0,60}(?:built|made|created|collected)|méthodologie|méthode|"
    r"traitement|nettoyage)\b",
    re.I,
)
_METHOD_T = re.compile(
    r"\b(?:we|was|were|been|are|is)\s+(?:then\s+|first\s+|also\s+)?(?:pre-?processed|cleaned|filtered|de-?duplicated|normali[sz]ed|"
    r"annotated|labell?ed|resampled|aggregated|tokeni[sz]ed|anonymi[sz]ed|adjusted)\b"
    r"|\bmethodology\b|\bméthodologie\b|\bwas (?:done|made|created|generated|built) by\b",
    re.I,
)
_USAGE_CODE = re.compile(
    r"load_dataset|read_parquet|read_csv|read_json|scan_parquet|hf_hub_download|snapshot_download|hf download|"
    r"huggingface-cli|hf://|from datasets import|duckdb|polars",
    re.I,
)


def _without_comments(text: str) -> str:
    out, position = [], 0
    while (start := text.find("<!--", position)) >= 0:
        end = text.find("-->", start + 4)
        if end < 0:
            break
        out.append(text[position:start])
        position = end + 3
    return "".join(out) + text[position:]


def _split(text: str) -> tuple[str, list[tuple[int, str, list[str]]], list[str]]:
    """Return (body, [(heading level, title, own lines)], code lines), front matter removed."""
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        close = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == "---"), 0)
        lines = lines[close + 1:] if close else lines
    lines = _without_comments("\n".join(lines)).split("\n")
    sections: list[tuple[int, str, list[str]]] = [(0, "", [])]
    code: list[str] = []
    fence = None
    for line in lines:
        marker = line.lstrip()[:3]
        if fence:
            if marker == fence:
                fence = None
            else:
                code.append(line)
        elif marker in {"```", "~~~"}:
            fence = marker
        elif heading := _HEADING.match(line):
            sections.append((len(heading.group(1)), heading.group(2).strip(" \t#")[:200], []))
        else:
            sections[-1][2].append(line)
    return "\n".join(lines), sections, code


def analyse_readme(text: str) -> dict[str, Any]:
    body, raw_sections, code_lines = _split(text[:MAX_README_CHARS].replace("\r\n", "\n"))
    code = "\n".join(code_lines)
    template_gaps = 0
    own: list[str] = []
    for _, _, lines in raw_sections:
        content, gaps = _TEMPLATE.subn("", "\n".join(lines))
        template_gaps += gaps
        own.append(content)
    prose = "\n".join(own)

    def section_is_filled(index: int) -> bool:
        """Text under the heading or its sub-headings, up to the next heading of the same level."""
        level, length = raw_sections[index][0], len(own[index].strip())
        for (other, _, _), content in zip(raw_sections[index + 1:], own[index + 1:]):
            if other <= level or length >= 20:
                break
            length += len(content.strip())
        return length >= 20

    def documented(heading: re.Pattern[str], inline: re.Pattern[str]) -> bool:
        titled = (i for i, (_, title, _) in enumerate(raw_sections) if heading.search(title))
        return any(section_is_filled(i) for i in titled) or bool(inline.search(prose))

    return {
        "words": len(re.findall(r"\w+", prose)),
        "template_gaps": template_gaps,
        "provenance": documented(_PROVENANCE_H, _PROVENANCE_T),
        "method": documented(_METHOD_H, _METHOD_T),
        "usage": bool(_USAGE_CODE.search(code)) or bool(re.search(r"load_dataset\(|read_parquet\(", prose)),
        "license_in_text": bool(re.search(r"\blicen[cs]ed?\b|\blicence\b|\bpublic domain\b|\bCC[- ]BY\b|\bCC0\b", prose, re.I)),
        "body": body,
    }


def declared_license(hub: dict[str, Any]) -> list[str]:
    card = hub.get("cardData") or {}
    value = card.get("license")
    values = value if isinstance(value, list) else [value]
    found = [str(v) for v in values if v]
    if not found:
        found = [t.split(":", 1)[1] for t in hub.get("tags") or [] if isinstance(t, str) and t.startswith("license:")]
    name = card.get("license_name")
    return [str(name) if v == "other" and name else v for v in found]


def _license(ev: Evidence, readme: dict[str, Any] | None) -> Check:
    values = declared_license(ev.hub)
    if values and all(v.lower() in {"unknown", "other"} for v in values):
        return Check("docs.license", "warning", "vague", "metadata", {"license": values[0]})
    if values:
        return Check("docs.license", "pass", "ok", "metadata", {"license": ", ".join(values)})
    files = [s.get("rfilename", "") for s in ev.hub.get("siblings") or []]
    if any(re.match(r"^licen[cs]e(\.\w+)?$", f, re.I) for f in files):
        return Check("docs.license", "warning", "file_only", "metadata")
    if readme and readme["license_in_text"]:
        return Check("docs.license", "warning", "text_only", "readme")
    return Check("docs.license", "warning", "missing", "metadata")


def run(ev: Evidence) -> list[Check]:
    exists = any(s.get("rfilename") == "README.md" for s in ev.hub.get("siblings") or [])
    missing = ev.readme.state == "not_found" or (ev.readme.state == "skipped" and not exists)
    if missing or (ev.readme.ok and not ev.readme.data.strip()):
        absent = [Check(i, "warning", "no_readme", "readme") for i in IDS if i not in {"docs.readme", "docs.license"}]
        return [Check("docs.readme", "warning", "missing", "readme"), _license(ev, None), *absent]
    if not ev.readme.ok:
        return [_license(ev, None), *(unread(i, ev.readme.state) for i in IDS if i != "docs.license")]

    readme = analyse_readme(ev.readme.data)
    checks = [_license(ev, readme)]
    if readme["template_gaps"]:
        checks.append(Check("docs.readme", "warning", "template", "readme", {"count": readme["template_gaps"]}))
    elif readme["words"] < 40:
        checks.append(Check("docs.readme", "warning", "short", "readme", {"words": readme["words"]}))
    else:
        checks.append(Check("docs.readme", "pass", "ok", "readme", {"words": readme["words"]}))
    for key in ("provenance", "method", "usage"):
        found = readme[key]
        checks.append(Check(f"docs.{key}", "pass" if found else "warning", "ok" if found else "missing", "readme"))
    checks.append(_columns(ev, readme["body"]))
    return checks


def _columns(ev: Evidence, body: str) -> Check:
    names = [c.name for c in ev.columns]
    if not names:
        return unread("docs.columns", "denied" if ev.gated else "unavailable")
    lowered = body.lower()

    def mentioned(name: str) -> bool:
        name = name.lower()  # the cheap substring test keeps datasets with thousands of columns fast
        return name in lowered and bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", lowered))

    absent = [n for n in names if not mentioned(n)]
    params = {"found": len(names) - len(absent), "count": len(names), "names": absent[:6]}
    if len(absent) > len(names) / 2:
        return Check("docs.columns", "warning", "missing", "readme", params, absent)
    return Check("docs.columns", "pass", "ok" if not absent else "mostly", "readme", params, absent)
