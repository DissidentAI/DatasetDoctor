"""Markdown export. Input is a localized report."""

from __future__ import annotations

from typing import Any

from .i18n import GROUP_TITLES, REASONS, STATUS, compact, data_size, number, percent

_T = {
    "en": {
        "title": "DatasetDoctor report", "generated": "Generated", "revision": "Revision", "subset": "Subset and split",
        "rows": "Rows in split", "size": "Dataset size", "columns": "Columns", "license": "Declared license",
        "none": "none declared", "unknown": "unavailable", "estimated": "estimated",
        "read": "What was read", "sampled": "Sampled rows", "of": "of", "full": "the whole split",
        "windows": "{n} evenly spaced windows", "stats": "Official statistics", "bytes": "Data transferred",
        "requests": "requests", "partial": "first {rows} rows only", "whole": "whole split",
        "todo": "What to look at", "nothing": "No warning among the checks that ran.", "results": "All checks",
        "rows_label": "Rows", "check": "Check", "result": "Result", "finding": "Finding", "basis": "Based on",
        "missing": "Unavailable information", "all_ok": "Every source answered.",
        "limits": "Limits of this report",
        "limit_lines": [
            "Findings from the sample describe the sampled rows only. They are not a complete list of errors.",
            "A pass means the check found nothing in what it read, not that the dataset is ready for training.",
            "Documentation checks search for keywords and can miss unusual wording.",
            "A missing license is a missing piece of information, not a violation.",
        ],
    },
    "fr": {
        "title": "Rapport DatasetDoctor", "generated": "Généré le", "revision": "Révision", "subset": "Sous-ensemble et split",
        "rows": "Lignes du split", "size": "Taille du dataset", "columns": "Colonnes", "license": "Licence déclarée",
        "none": "aucune déclarée", "unknown": "indisponible", "estimated": "estimation",
        "read": "Ce qui a été lu", "sampled": "Lignes échantillonnées", "of": "sur", "full": "le split entier",
        "windows": "{n} fenêtres régulièrement espacées", "stats": "Statistiques officielles", "bytes": "Données transférées",
        "requests": "requêtes", "partial": "{rows} premières lignes seulement", "whole": "split entier",
        "todo": "À regarder", "nothing": "Aucun avertissement parmi les contrôles exécutés.", "results": "Tous les contrôles",
        "rows_label": "Lignes", "check": "Contrôle", "result": "Résultat", "finding": "Constat", "basis": "Fondé sur",
        "missing": "Informations indisponibles", "all_ok": "Toutes les sources ont répondu.",
        "limits": "Limites de ce rapport",
        "limit_lines": [
            "Les constats sur l’échantillon ne décrivent que les lignes lues. Ce n’est pas une liste complète d’erreurs.",
            "« Conforme » signifie que rien n’a été trouvé dans ce qui a été lu, pas que le dataset est prêt pour l’entraînement.",
            "Les contrôles de documentation cherchent des mots-clés et peuvent manquer une formulation inhabituelle.",
            "Une licence absente est une information manquante, pas une violation.",
        ],
    },
}


def _cell(text: Any) -> str:
    """Column names come from strangers: keep them from breaking the table or injecting markup."""
    return (str(text).replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;").replace("`", "'")
            .replace("[", "\\[").replace("]", "\\]").replace("\r", " ").replace("\n", " "))


def to_markdown(report: dict[str, Any]) -> str:
    lang = report["lang"]
    t, status = _T[lang], STATUS[lang]
    d, size, cov, sel = report["dataset"], report["size"], report["coverage"], report["selection"]
    unknown = t["unknown"]

    rows = unknown if size["rows"] is None else number(size["rows"], lang) + (f" ({t['estimated']})" if size["rows_estimated"] else "")
    out = [
        f"# {t['title']}: {d['id']}", "",
        f"<{d['url']}>", "",
        "| | |", "| --- | --- |",
        f"| {t['generated']} | {report['generated_at']} |",
        f"| {t['revision']} | {(d['revision'] or unknown)[:12]} |",
        f"| {t['subset']} | {_cell(sel['config'] or unknown)} / {_cell(sel['split'] or unknown)} |",
        f"| {t['rows']} | {rows} |",
        f"| {t['size']} | {data_size(size['dataset_bytes'], lang) if size['dataset_bytes'] else unknown} |",
        f"| {t['columns']} | {size['columns'] or unknown} |",
        f"| {t['license']} | {_cell(', '.join(d['license'])) or t['none']} |", "",
        " / ".join(f"**{report['tally'][s]}** {status[s]}" for s in ("pass", "warning", "not_checked", "error")), "",
        f"## {t['read']}", "",
    ]
    sampled = number(cov["sampled_rows"], lang)
    if cov["full_read"]:
        sampled += f" ({t['full']})"
    elif cov["sampled_rows"] and size["rows"]:
        share = percent(cov["sampled_rows"] / size["rows"], lang)
        sampled += f" {t['of']} {number(size['rows'], lang)} ({share}), " + t["windows"].format(n=len(cov["windows"]))
    out.append(f"- {t['sampled']}: {sampled}")
    if cov["stats_rows"] is not None:
        reach = t["partial"].format(rows=compact(cov["stats_rows"], lang)) if cov["stats_partial"] else t["whole"]
        out.append(f"- {t['stats']}: {reach}")
    else:
        out.append(f"- {t['stats']}: {unknown}")
    out.append(f"- {t['bytes']}: {data_size(cov['bytes_read'], lang)}, {cov['requests']} {t['requests']}")

    out += ["", f"## {t['todo']}", ""]
    warnings = [c for c in report["checks"] if c["status"] == "warning"]
    if not warnings:
        out.append(t["nothing"])
    for c in warnings:
        out.append(f"- **{c['title']}**: {_cell(c['finding'])}" + (f" {c['advice']}" if c["advice"] else ""))
        if c["rows"]:
            out.append(f"  - {t['rows_label']}: " + ", ".join(str(r) for r in c["rows"]))

    out += ["", f"## {t['results']}", ""]
    for group in dict.fromkeys(c["group"] for c in report["checks"]):
        out += [f"### {GROUP_TITLES[lang][group]}", "",
                f"| {t['check']} | {t['result']} | {t['finding']} | {t['basis']} |", "| --- | --- | --- | --- |"]
        out += [f"| {c['title']} | {status[c['status']]} | {_cell(c['finding'])} | {c['basis']} |"
                for c in report["checks"] if c["group"] == group]
        out.append("")

    out += [f"## {t['missing']}", ""]
    failed = [s for s in report["sources"] if s["state"] != "ok"]
    out += [f"- {s['name']}: {REASONS[lang].get(s['state'], s['state'])}"
            + (f" (HTTP {s['http']})" if s["http"] else "") for s in failed] or [t["all_ok"]]
    out += ["", f"## {t['limits']}", ""] + [f"- {line}" for line in t["limit_lines"]]
    out += ["", f"DatasetDoctor {report['tool']['version']}, DissidentAI. Check your dataset before you train."]
    return "\n".join(out) + "\n"
