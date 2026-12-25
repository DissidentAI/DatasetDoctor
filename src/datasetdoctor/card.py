"""PNG card for sharing: 1200 x 630, drawn at double size.

It shows the same three things as the report header: which dataset, how much of it
was actually read, and what the checks returned. There is no global score.
"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .i18n import STATUS, compact, data_size, percent

W, H, S = 1200, 630, 2
NIGHT, WELL, RULE = "#0E1C40", "#08122C", "#2D4172"
INK, MUTED, CYAN, STEEL = "#EAF0FB", "#A9B9DA", "#36D3F2", "#6483C4"
COLORS = {"pass": "#59D499", "warning": "#F4B740", "not_checked": "#8DA0C4", "error": "#FF7A70"}
_FONT = Path(__file__).parent / "fonts" / "Archivo.ttf"

_T = {
    "en": {
        "rows": "rows", "columns": "columns", "license": "License: {v}", "no_license": "No license declared",
        "sampled": "{n} rows sampled", "enlarged": " (marks enlarged)", "full": "All {n} rows read", "stats": "official statistics: first {n} rows",
        "stats_full": "official statistics: whole split", "none": "No rows could be read",
        "read": "{read} read out of {size}", "read_only": "{read} read", "look": "Worth a look",
        "clean": "No warning among the checks that ran", "slogan": "Check your dataset before you train.",
        "note": "Findings describe the sample, not the whole dataset.", "more": "and {n} more",
    },
    "fr": {
        "rows": "lignes", "columns": "colonnes", "license": "Licence : {v}", "no_license": "Aucune licence déclarée",
        "sampled": "{n} lignes échantillonnées", "enlarged": " (repères agrandis)", "full": "Les {n} lignes ont été lues",
        "stats": "statistiques officielles : {n} premières lignes",
        "stats_full": "statistiques officielles : split entier", "none": "Aucune ligne n’a pu être lue",
        "read": "{read} lus sur {size}", "read_only": "{read} lus", "look": "À regarder",
        "clean": "Aucun avertissement parmi les contrôles exécutés", "slogan": "Check your dataset before you train.",
        "note": "Les constats décrivent l’échantillon, pas tout le dataset.", "more": "et {n} de plus",
    },
}


@lru_cache(maxsize=64)
def _font(size: int, weight: int = 400, width: int = 100) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(_FONT), size * S)
    font.set_variation_by_axes([weight, width])
    return font


class _Canvas:
    def __init__(self) -> None:
        self.image = Image.new("RGB", (W * S, H * S), NIGHT)
        self.draw = ImageDraw.Draw(self.image)

    def rect(self, x0: float, y0: float, x1: float, y1: float, fill: str, radius: float = 0) -> None:
        box = (round(x0 * S), round(y0 * S), round(x1 * S) - 1, round(y1 * S) - 1)
        if radius:
            self.draw.rounded_rectangle(box, radius * S, fill=fill)
        else:
            self.draw.rectangle(box, fill=fill)

    def text(self, x: float, y: float, text: str, font: ImageFont.FreeTypeFont, fill: str = INK, anchor: str = "ls") -> float:
        text = text.replace("\u202f", " ").replace("\u00a0", " ")
        self.draw.text((x * S, y * S), text, font=font, fill=fill, anchor=anchor)
        return self.draw.textlength(text, font=font) / S

    def fit(self, text: str, limit: float, sizes: range, weight: int, width: int) -> tuple[str, ImageFont.FreeTypeFont]:
        for size in sizes:
            font = _font(size, weight, width)
            if self.draw.textlength(text, font=font) / S <= limit:
                return text, font
        while len(text) > 4 and self.draw.textlength(text + "…", font=font) / S > limit:
            text = text[:-1]
        return text + "…", font


def draw_mark(c: _Canvas, x: float, y: float, size: float) -> None:
    """Three by three table cells; the lit ones form a cross."""
    gap = size * 0.1
    cell = (size - 2 * gap) / 3
    for row in range(3):
        for col in range(3):
            lit = row == 1 or col == 1
            px, py = x + col * (cell + gap), y + row * (cell + gap)
            c.rect(px, py, px + cell, py + cell, CYAN if lit else RULE, cell * 0.18)


def _core(c: _Canvas, report: dict[str, Any], x: float, y: float, w: float, h: float) -> None:
    """The whole split as one bar, with only the parts that were read lit up."""
    size, cov = report["size"], report["coverage"]
    c.rect(x, y, x + w, y + h, WELL, 6)
    total = size["rows"]
    if not total:
        return
    if cov["stats_rows"]:
        reach = min(1.0, cov["stats_rows"] / total)
        c.rect(x, y + h - 10, x + max(2, w * reach), y + h, STEEL)
    for window in cov["windows"]:
        if window["state"] != "ok" or not window["rows"]:
            continue
        left = x + w * window["start"] / total
        width = max(3.0, w * window["rows"] / total)
        left = min(left, x + w - width)
        c.rect(left, y, left + width, y + h - 14, CYAN)


def _status_icon(c: _Canvas, status: str, x: float, y: float, r: float, quiet: bool) -> None:
    """Shape as well as color, so the card survives grayscale and color blindness."""
    color, d = RULE if quiet else COLORS[status], c.draw
    p = lambda *pts: [(px * S, py * S) for px, py in pts]  # noqa: E731
    if status == "warning":
        d.polygon(p((x, y - r), (x + r * 1.1, y + r * 0.85), (x - r * 1.1, y + r * 0.85)), fill=color)
        d.line(p((x, y - r * 0.35), (x, y + r * 0.25)), fill=NIGHT, width=round(2.2 * S))
        d.line(p((x, y + r * 0.45), (x, y + r * 0.65)), fill=NIGHT, width=round(2.2 * S))
        return
    box = [(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S]
    if status == "not_checked":
        d.ellipse(box, outline=color, width=round(2.4 * S))
        d.line(p((x - r * 0.45, y), (x + r * 0.45, y)), fill=color, width=round(2.4 * S))
        return
    d.ellipse(box, fill=color)
    if status == "pass":
        d.line(p((x - r * 0.45, y + r * 0.02), (x - r * 0.1, y + r * 0.38), (x + r * 0.48, y - r * 0.35)),
               fill=NIGHT, width=round(2.4 * S), joint="curve")
    else:
        d.line(p((x - r * 0.36, y - r * 0.36), (x + r * 0.36, y + r * 0.36)), fill=NIGHT, width=round(2.4 * S))
        d.line(p((x + r * 0.36, y - r * 0.36), (x - r * 0.36, y + r * 0.36)), fill=NIGHT, width=round(2.4 * S))


def render_card(report: dict[str, Any]) -> bytes:
    lang = report["lang"]
    t = _T[lang]
    c = _Canvas()
    left, right = 64, W - 64
    size, cov, dataset = report["size"], report["coverage"], report["dataset"]

    draw_mark(c, left, 44, 34)
    c.text(left + 48, 70, "DatasetDoctor", _font(24, 650, 112))
    c.text(right, 70, "DissidentAI", _font(20, 450), MUTED, "rs")

    owner, _, name = dataset["id"].rpartition("/")
    if owner:
        c.text(left, 142, f"{owner} /", _font(24, 450), MUTED)
    text, font = c.fit(name, right - left, range(62, 29, -2), 700, 108)
    c.text(left, 200, text, font)

    facts = []
    if size["rows"] is not None:
        facts.append(f"{compact(size['rows'], lang)} {t['rows']}")
    if size["dataset_bytes"]:
        facts.append(data_size(size["dataset_bytes"], lang))
    if size["columns"]:
        facts.append(f"{size['columns']} {t['columns']}")
    facts.append(t["license"].format(v=", ".join(dataset["license"])) if dataset["license"] else t["no_license"])
    x = left
    for fact in facts:
        x += c.text(x, 240, fact[:48], _font(23, 500)) + 34

    _core(c, report, left, 272, right - left, 62)
    if cov["sampled_rows"]:
        key = "full" if cov["full_read"] else "sampled"
        legend = t[key].format(n=compact(cov["sampled_rows"], lang))
        if size["rows"] and cov["windows"][0]["rows"] / size["rows"] * (right - left) < 3:
            legend += t["enlarged"]
        c.rect(left, 353, left + 12, 365, CYAN)
        x = left + 20 + c.text(left + 20, 365, legend, _font(19, 500)) + 30
        if cov["stats_rows"]:
            label = t["stats"].format(n=compact(cov["stats_rows"], lang)) if cov["stats_partial"] else t["stats_full"]
            c.rect(x, 353, x + 12, 365, STEEL)
            c.text(x + 20, 365, label, _font(19, 450), MUTED)
    else:
        c.text(left, 365, t["none"], _font(19, 500), MUTED)
    read = data_size(cov["bytes_read"], lang)
    if size["dataset_bytes"] and size["dataset_bytes"] > cov["bytes_read"]:
        line = t["read"].format(read=read, size=data_size(size["dataset_bytes"], lang))
    else:
        line = t["read_only"].format(read=read)
    c.text(right, 365, line, _font(19, 450), MUTED, "rs")

    y = 452
    for i, status in enumerate(("pass", "warning", "not_checked", "error")):
        x = left + (i % 2) * 200
        row = y + (i // 2) * 66
        count = report["tally"][status]
        _status_icon(c, status, x + 14, row - 13, 13, quiet=not count)
        width = c.text(x + 40, row, str(count), _font(36, 700, 108), INK if count else MUTED)
        c.text(x + 40 + width + 10, row, STATUS[lang][status], _font(19, 450), MUTED)

    warnings = [k["title"] for k in report["checks"] if k["status"] in {"warning", "error"}]
    column = 560
    if warnings:
        c.text(column, 430, t["look"], _font(20, 500), MUTED)
        # Six slots in two columns; the last one says how many more there are.
        shown = warnings if len(warnings) <= 6 else warnings[:5] + [t["more"].format(n=len(warnings) - 5)]
        longest = max(shown, key=lambda s: c.draw.textlength(s, font=_font(22, 550)))
        _, font = c.fit(longest, 278, range(22, 16, -1), 550, 100)  # one size for the whole list
        for i, title in enumerate(shown):
            c.text(column + (i // 3) * 300, 462 + (i % 3) * 32, title, font)
    else:
        c.text(column, 462, t["clean"], _font(22, 550))

    c.rect(left, 560, right, 561, RULE)
    c.text(left, 596, t["slogan"], _font(20, 600, 106))
    c.text(right, 596, t["note"], _font(18, 450), MUTED, "rs")

    out = io.BytesIO()
    c.image.save(out, "PNG", optimize=True)
    return out.getvalue()
