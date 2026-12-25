"""Report wording, English and French.

Checks are language-neutral (`id`, `variant`, `params`). This module turns them into
sentences. The same wording is used by the web app, the Markdown export and the PNG card.
"""

from __future__ import annotations

import string
from typing import Any

LANGS = ("en", "fr")


def pick_lang(value: str | None) -> str:
    return value if value in LANGS else "en"


def number(value: Any, lang: str) -> str:
    if value is None:
        return "?"
    if isinstance(value, float) and not value.is_integer():
        text = f"{value:,.4g}" if abs(value) < 1000 else f"{value:,.1f}"
    else:
        text = f"{int(value):,}"
    return text if lang == "en" else text.replace(",", "\u202f").replace(".", ",")


def compact(value: float | None, lang: str) -> str:
    if value is None:
        return "?"
    units = [(1e12, "T", "\u00a0000\u00a0Md"), (1e9, "B", "\u00a0Md"), (1e6, "M", "\u00a0M")]
    for size, en, fr in units:
        if value >= size:
            if lang == "fr" and size == 1e12:
                return number(round(value / 1e9), lang) + "\u00a0Md"
            text = f"{value / size:.2f}".rstrip("0").rstrip(".")
            return text + en if lang == "en" else text.replace(".", ",") + fr
    return number(value, lang)


def data_size(value: float | None, lang: str) -> str:
    if value is None:
        return "?"
    units = ("B", "KB", "MB", "GB", "TB", "PB") if lang == "en" else ("o", "Ko", "Mo", "Go", "To", "Po")
    index = 0
    value = float(value)
    while value >= 1000 and index < len(units) - 1:
        value /= 1000
        index += 1
    text = f"{value:.0f}" if index == 0 or value >= 100 else f"{value:.1f}".removesuffix(".0")
    return f"{text if lang == 'en' else text.replace('.', ',')}\u00a0{units[index]}"


def percent(share: float | None, lang: str) -> str:
    """Never rounds a small non-zero share to zero, nor an incomplete one to 100."""
    if share is None:
        return "?"
    value = share * 100
    if value == 0 or value >= 100:
        text = f"{value:.0f}"
    elif value > 99.9:
        text = ">99.9"
    elif value >= 10:
        text = f"{value:.1f}".removesuffix(".0")
    elif value >= 0.01:
        text = f"{value:.2f}".rstrip("0").rstrip(".")
    elif value >= 0.00001:
        text = f"{value:.5f}".rstrip("0")
    else:
        text = "<0.00001"
    return f"{text}%" if lang == "en" else f"{text.replace('.', ',')}\u00a0%"


class _Formatter(string.Formatter):
    """Adds locale-aware formats: {n:n} {b:size} {s:pct} {names:list} {n:s|row|rows}."""

    def __init__(self, lang: str):
        self.lang = lang

    def format_field(self, value: Any, spec: str) -> str:
        if spec == "n":
            return number(value, self.lang)
        if spec == "c":
            return compact(value, self.lang)
        if spec == "size":
            return data_size(value, self.lang)
        if spec == "pct":
            return percent(value, self.lang)
        if spec == "list":
            return ", ".join(str(v) for v in value)
        if spec == "reason":
            return REASONS[self.lang].get(value, str(value))
        if spec.startswith("s|"):
            one, many = spec[2:].split("|")
            singular = value == 1 or (self.lang == "fr" and value == 0)
            return one if singular else many
        return super().format_field(value, spec)


REASONS = {
    "en": {
        "rate_limited": "Hugging Face limited the request rate",
        "timeout": "the request timed out",
        "unavailable": "the service did not answer correctly",
        "invalid": "the answer could not be read",
    },
    "fr": {
        "rate_limited": "Hugging Face a limité le débit des requêtes",
        "timeout": "la requête a expiré",
        "unavailable": "le service n’a pas répondu correctement",
        "invalid": "la réponse était illisible",
    },
}

GROUP_TITLES = {
    "en": {"access": "Access", "structure": "Structure", "completeness": "Completeness",
           "sample": "Row sample", "market": "OHLCV rules", "docs": "Documentation"},
    "fr": {"access": "Accès", "structure": "Structure", "completeness": "Complétude",
           "sample": "Échantillon de lignes", "market": "Règles OHLCV", "docs": "Documentation"},
}

STATUS = {
    "en": {"pass": "Pass", "warning": "Warning", "not_checked": "Not checked", "error": "Error"},
    "fr": {"pass": "Conforme", "warning": "À vérifier", "not_checked": "Non contrôlé", "error": "Erreur"},
}

_NO_SOURCE = {
    "en": {
        "failed": "This check could not run: {reason:reason}.",
        "limit": "Reading this would exceed DatasetDoctor’s own limits, so it was skipped.",
        "pending": "Hugging Face is still computing this information. Try again later.",
        "unavailable": "Hugging Face does not provide the information this check needs.",
        "gated": "Access requires a login. DatasetDoctor never uses one.",
        "no_text": "There is no text column to look at.",
        "no_rows": "The split has no rows.",
        "no_readme": "There is no README to look at.",
    },
    "fr": {
        "failed": "Ce contrôle n’a pas pu s’exécuter : {reason:reason}.",
        "limit": "Cette lecture dépasserait les limites de DatasetDoctor, elle a donc été ignorée.",
        "pending": "Hugging Face calcule encore cette information. Réessayez plus tard.",
        "unavailable": "Hugging Face ne fournit pas l’information nécessaire à ce contrôle.",
        "gated": "L’accès demande une connexion. DatasetDoctor n’en utilise jamais.",
        "no_text": "Aucune colonne de texte à examiner.",
        "no_rows": "Le split ne contient aucune ligne.",
        "no_readme": "Il n’y a pas de README à examiner.",
    },
}

TITLES = {
    "en": {
        "access.public": "Public access",
        "access.viewer": "Dataset viewer coverage",
        "structure.configs": "Subsets and splits",
        "structure.size": "Row count",
        "structure.schema": "Column names",
        "structure.parquet": "Parquet files",
        "structure.footers": "Schema consistency across files",
        "completeness.missing": "Missing values",
        "completeness.constant": "Constant columns",
        "completeness.bounds": "Suspicious minimum or maximum",
        "completeness.labels": "Label balance",
        "sample.duplicates": "Duplicate rows",
        "sample.empty": "Empty columns",
        "sample.types": "Values match declared types",
        "sample.mixed": "Numbers stored as text",
        "sample.placeholders": "Hidden missing values",
        "sample.encoding": "Text encoding",
        "sample.emails": "Email addresses",
        "market.range": "High and low contain open and close",
        "market.positive": "Prices above zero",
        "market.volume": "Volume not negative",
        "market.keys": "One bar per timestamp",
        "market.order": "Bars in time order",
        "market.beyond": "Beyond simple rules",
        "docs.license": "Declared license",
        "docs.readme": "Dataset card",
        "docs.provenance": "Provenance",
        "docs.method": "Methodology",
        "docs.usage": "Usage example",
        "docs.columns": "Columns described",
    },
    "fr": {
        "access.public": "Accès public",
        "access.viewer": "Couverture du dataset viewer",
        "structure.configs": "Sous-ensembles et splits",
        "structure.size": "Nombre de lignes",
        "structure.schema": "Noms de colonnes",
        "structure.parquet": "Fichiers Parquet",
        "structure.footers": "Cohérence du schéma entre fichiers",
        "completeness.missing": "Valeurs manquantes",
        "completeness.constant": "Colonnes constantes",
        "completeness.bounds": "Minimum ou maximum suspect",
        "completeness.labels": "Équilibre des classes",
        "sample.duplicates": "Lignes dupliquées",
        "sample.empty": "Colonnes vides",
        "sample.types": "Valeurs conformes aux types déclarés",
        "sample.mixed": "Nombres stockés en texte",
        "sample.placeholders": "Valeurs manquantes cachées",
        "sample.encoding": "Encodage du texte",
        "sample.emails": "Adresses e-mail",
        "market.range": "High et low encadrent open et close",
        "market.positive": "Prix supérieurs à zéro",
        "market.volume": "Volume non négatif",
        "market.keys": "Une seule barre par horodatage",
        "market.order": "Barres dans l’ordre du temps",
        "market.beyond": "Au-delà des règles simples",
        "docs.license": "Licence déclarée",
        "docs.readme": "Fiche du dataset",
        "docs.provenance": "Provenance",
        "docs.method": "Méthodologie",
        "docs.usage": "Exemple d’utilisation",
        "docs.columns": "Colonnes décrites",
    },
}

# "check.variant": (finding, advice or None)
MESSAGES: dict[str, dict[str, tuple[str, str | None]]] = {
    "en": {
        "access.public.ok": ("Anyone can read this dataset without an account.", None),
        "access.public.gated": (
            "This dataset is gated: its rows need a login, so only public card metadata was read.",
            "Request access on Hugging Face, then review the data under your own account."),
        "access.public.disabled": ("Hugging Face has disabled this dataset.", "Read the notice on the dataset page before relying on it."),
        "access.viewer.ok": ("Rows and statistics are available through the dataset viewer.", None),
        "access.viewer.partial": (
            "The viewer only covers the first {rows:c} rows, out of about {total:c}.",
            "Treat every finding below as a description of the beginning of the dataset. Publish Parquet files to get full coverage."),
        "access.viewer.partial_unknown": (
            "The viewer only covers the beginning of this dataset.",
            "Treat every finding below as a description of the beginning of the dataset."),
        "access.viewer.limited": ("The viewer works, but does not offer: {missing:list}.", None),
        "access.viewer.off": (
            "The dataset viewer cannot display this dataset.",
            "Publish the data as Parquet, CSV or JSON Lines so people can inspect it before downloading."),
        "structure.configs.ok": ("Examined subset “{config}”, split “{split}”.", None),
        "structure.configs.failed": (
            "Hugging Face could not process these subsets: {names:list}.",
            "Open the dataset viewer to read the error for each subset."),
        "structure.size.ok": ("{rows:n} {rows:s|row|rows} in this split.", None),
        "structure.size.estimated": ("About {rows:n} rows in this split, as estimated by Hugging Face.", None),
        "structure.schema.ok": ("{count:n} {count:s|column|columns}, all with distinct names.", None),
        "structure.schema.clash": (
            "Some column names differ only by case or spaces: {names:list}.",
            "Rename them. Several engines, DuckDB included, treat column names as case-insensitive."),
        "structure.schema.index": (
            "Leftover index columns: {names:list}.",
            "Drop them before publishing, for example with index=False in pandas."),
        "structure.parquet.ok": ("{files:n} Parquet {files:s|file|files}, {bytes:size} in total.", None),
        "structure.footers.ok": ("The {read:n} files examined, out of {files:n}, share the same columns and types.", None),
        "structure.footers.single": ("The split is a single file, so its schema cannot drift.", None),
        "structure.footers.one_of_many": ("Only one file footer out of {files:n} could be read, so files were not compared.", None),
        "structure.footers.drift": (
            "Columns differ between the {read:n} files examined, out of {files:n}: {names:list}.",
            "Cast every file to one schema, or readers may fail midway through the dataset."),
        "completeness.missing.none": ("No missing value in {count:n} columns.", None),
        "completeness.missing.low": ("At most {share:pct} missing, in “{worst}”.", None),
        "completeness.missing.high": (
            "{count:n} {count:s|column has|columns have} at least 5% missing values. The highest is “{worst}”, at {share:pct}.",
            "Decide how to handle them before training: drop, impute, or add a “was missing” feature."),
        "completeness.missing.empty": (
            "Entirely empty: {names:list}.",
            "Remove these columns, or check whether the export lost their content."),
        "completeness.constant.none": ("No column holds a single repeated value.", None),
        "completeness.constant.found": (
            "One value everywhere in: {names:list}.",
            "A constant column carries no signal. Drop it, or check whether these rows are only one slice of the data."),
        "completeness.constant.too_small": ("There are too few rows to tell.", None),
        "completeness.bounds.none": ("No minimum or maximum looks like a code such as 9999 or -999.", None),
        "completeness.bounds.found": (
            "The minimum or maximum is exactly {value:n} in: {names:list}. That often means a cap or a missing-value code.",
            "Look at the rows holding this value. If it is a code, replace it with null before computing anything."),
        "completeness.bounds.no_numbers": ("There is no numeric column to look at.", None),
        "completeness.labels.ok": ("In “{name}”, the largest class is {ratio:n} times the smallest.", None),
        "completeness.labels.imbalanced": (
            "In “{name}”, “{top}” appears {ratio:n} times more often than “{low}”.",
            "Use stratified splits and per-class metrics. Accuracy alone will look better than it is."),
        "completeness.labels.unlabeled": (
            "“{name}” has {count:n} rows without a label ({share:pct}).",
            "Filter out rows labelled -1 before training or scoring."),
        "sample.duplicates.none": ("No exact duplicate among {sampled:n} sampled rows.", None),
        "sample.duplicates.found": (
            "{count:n} of {sampled:n} sampled rows {count:s|repeats|repeat} an earlier sampled row exactly.",
            "Deduplicate the full split, and check that duplicates do not straddle train and test."),
        "sample.duplicates.not_comparable": (
            "Rows contain images, audio or truncated text, so they cannot be compared reliably here.", None),
        "sample.empty.none": ("Every column has at least one value in the sample.", None),
        "sample.empty.found": (
            "No value in any of the {sampled:n} sampled rows for: {names:list}.",
            "Check the full column. It may be empty, or filled only in some files."),
        "sample.types.none": ("All {sampled:n} sampled rows match the declared types.", None),
        "sample.types.found": (
            "{count:n} sampled {count:s|value does|values do} not match the declared type in: {names:list}.",
            "Compare the schema with the source files, then cast or correct these columns."),
        "sample.mixed.none": ("No text column in the sample looks numeric.", None),
        "sample.mixed.numbers": (
            "Stored as text but numeric in the sample: {names:list}.",
            "Cast to a numeric type, unless these are identifiers."),
        "sample.mixed.mixed": (
            "Numbers and words share the same column in: {names:list}.",
            "Check whether two formats were merged. Parse them separately if so."),
        "sample.placeholders.symbol_only": (
            "The only text column holds instrument symbols, where “NA” can be a real ticker.", None),
        "sample.placeholders.none": ("No “N/A”, “?” or empty text in the sample.", None),
        "sample.placeholders.found": (
            "{count:n} sampled {count:s|value looks|values look} like disguised gaps ({tokens:list}) in: {names:list}.",
            "Convert them to null. Official statistics count them as real values."),
        "sample.encoding.none": ("No garbled characters in the sample.", None),
        "sample.encoding.found": (
            "{count:n} of {sampled:n} sampled rows {count:s|contains|contain} garbled characters, in: {names:list}.",
            "Decode the source again as UTF-8, or repair the text with a tool such as ftfy."),
        "sample.emails.none": ("No email address pattern in the sample.", None),
        "sample.emails.found": (
            "{count:n} of {sampled:n} sampled rows {count:s|contains|contain} something shaped like an email address, in: {names:list}.",
            "Check whether this is personal data, then mask it or document why it is there."),
        "market.range.none": ("Holds for all {sampled:n} sampled bars.", None),
        "market.range.found": (
            "{count:n} of {sampled:n} sampled bars {count:s|breaks|break} the rule.",
            "Inspect these bars. Typical causes are bad ticks, mixed adjustments or swapped columns."),
        "market.range.unavailable": ("No sampled bar has all four prices.", None),
        "market.positive.none": ("Holds for all {sampled:n} sampled bars.", None),
        "market.positive.found": (
            "{count:n} of {sampled:n} sampled bars {count:s|has|have} a price at or below zero.",
            "Rare but possible for some futures. Otherwise treat these bars as bad data."),
        "market.volume.none": ("Holds for all {sampled:n} sampled bars. {zero:n} {zero:s|has|have} zero volume.", None),
        "market.volume.found": ("{count:n} of {sampled:n} sampled bars {count:s|has|have} a negative volume.", "Correct or drop these bars."),
        "market.volume.no_column": ("There is no volume column.", None),
        "market.volume.unavailable": ("No sampled bar has a volume.", None),
        "market.keys.none": ("No repeated {key:list} among {sampled:n} sampled bars.", None),
        "market.keys.found": (
            "{count:n} of {sampled:n} sampled bars {count:s|repeats|repeat} an earlier {key:list}.",
            "Keep one bar per key. Repeated bars distort returns and volume."),
        "market.keys.no_column": ("There is no timestamp column.", None),
        "market.order.none": ("Holds for all {sampled:n} neighbouring pairs in the sample.", None),
        "market.order.found": (
            "{count:n} of {sampled:n} neighbouring pairs {count:s|goes|go} back in time.",
            "Sort by instrument and time before building windows, or you will leak the future."),
        "market.order.unavailable": ("The sample has no neighbouring bars of the same instrument.", None),
        "market.beyond.always": (
            "Not examined: gaps, split and dividend adjustments, delisted instruments, and agreement with an exchange feed.",
            "Compare a few instruments with a reference source before backtesting."),
        "docs.license.ok": ("Declared as {license}.", None),
        "docs.license.missing": (
            "The card metadata declares no license. This says nothing about whether reuse is allowed.",
            "Ask the author, or if this is your dataset, add a license field to the card metadata."),
        "docs.license.vague": (
            "The license is declared as “{license}”, which does not say what is allowed.",
            "Look for the actual terms on the dataset page or ask the author."),
        "docs.license.file_only": (
            "A license file exists, but the card metadata does not declare it.",
            "Read the file. If this is your dataset, add the license field so tools can find it."),
        "docs.license.text_only": (
            "The README mentions a license, but the card metadata does not declare one.",
            "Read the README. If this is your dataset, add the license field so tools can find it."),
        "docs.readme.ok": ("The README has {words:n} words of text.", None),
        "docs.readme.short": ("The README has only {words:n} words of text.", "Describe what the data is, where it comes from and how it was made."),
        "docs.readme.template": (
            "{count:n} template {count:s|section is|sections are} still marked “More Information Needed”.",
            "Fill in these sections or delete them."),
        "docs.readme.missing": ("There is no README, or it is empty.", "Add a dataset card. Hugging Face provides a template."),
        "docs.provenance.ok": ("The README says something about where the data comes from.", None),
        "docs.provenance.missing": (
            "No statement about where the data comes from was detected.",
            "Name the original source, the collection dates and the collection method."),
        "docs.method.ok": ("The README says something about how the data was prepared.", None),
        "docs.method.missing": (
            "No description of how the data was prepared was detected.",
            "Describe the filtering, cleaning and transformations, so others can judge the data."),
        "docs.usage.ok": ("The README shows how to load the data.", None),
        "docs.usage.missing": ("No loading example was detected.", "Add a short snippet that loads the data and prints a row."),
        "docs.columns.ok": ("The README mentions all {count:n} columns.", None),
        "docs.columns.mostly": ("The README mentions {found:n} of {count:n} columns.", None),
        "docs.columns.missing": (
            "The README mentions only {found:n} of {count:n} columns.",
            "Add a table with the meaning and unit of each column."),
        "docs.columns.no_readme": ("There is no README to describe the columns.", None),
    },
    "fr": {
        "access.public.ok": ("Tout le monde peut lire ce dataset sans compte.", None),
        "access.public.gated": (
            "Ce dataset est à accès restreint : ses lignes demandent une connexion, seules les métadonnées publiques ont été lues.",
            "Demandez l’accès sur Hugging Face, puis examinez les données avec votre propre compte."),
        "access.public.disabled": ("Hugging Face a désactivé ce dataset.", "Lisez l’avis sur la page du dataset avant de vous y fier."),
        "access.viewer.ok": ("Les lignes et les statistiques sont disponibles dans le dataset viewer.", None),
        "access.viewer.partial": (
            "Le viewer ne couvre que les {rows:c} premières lignes, sur environ {total:c}.",
            "Lisez les constats ci-dessous comme une description du début du dataset. Publiez des fichiers Parquet pour une couverture complète."),
        "access.viewer.partial_unknown": (
            "Le viewer ne couvre que le début de ce dataset.",
            "Lisez les constats ci-dessous comme une description du début du dataset."),
        "access.viewer.limited": ("Le viewer fonctionne, mais sans : {missing:list}.", None),
        "access.viewer.off": (
            "Le dataset viewer ne peut pas afficher ce dataset.",
            "Publiez les données en Parquet, CSV ou JSON Lines pour qu’on puisse les examiner avant de les télécharger."),
        "structure.configs.ok": ("Sous-ensemble « {config} », split « {split} ».", None),
        "structure.configs.failed": (
            "Hugging Face n’a pas pu traiter ces sous-ensembles : {names:list}.",
            "Ouvrez le dataset viewer pour lire l’erreur de chacun."),
        "structure.size.ok": ("{rows:n} {rows:s|ligne|lignes} dans ce split.", None),
        "structure.size.estimated": ("Environ {rows:n} lignes dans ce split, selon l’estimation de Hugging Face.", None),
        "structure.schema.ok": ("{count:n} {count:s|colonne|colonnes}, toutes de noms distincts.", None),
        "structure.schema.clash": (
            "Certains noms de colonnes ne diffèrent que par la casse ou les espaces : {names:list}.",
            "Renommez-les. Plusieurs moteurs, dont DuckDB, ignorent la casse des noms de colonnes."),
        "structure.schema.index": (
            "Colonnes d’index oubliées : {names:list}.",
            "Supprimez-les avant publication, par exemple avec index=False dans pandas."),
        "structure.parquet.ok": ("{files:n} {files:s|fichier|fichiers} Parquet, {bytes:size} au total.", None),
        "structure.footers.ok": ("Les {read:n} fichiers examinés, sur {files:n}, ont les mêmes colonnes et les mêmes types.", None),
        "structure.footers.single": ("Le split tient en un seul fichier, son schéma ne peut donc pas varier.", None),
        "structure.footers.one_of_many": ("Un seul pied de fichier sur {files:n} a pu être lu, les fichiers n’ont donc pas été comparés.", None),
        "structure.footers.drift": (
            "Des colonnes diffèrent entre les {read:n} fichiers examinés, sur {files:n} : {names:list}.",
            "Convertissez tous les fichiers vers un même schéma, sinon la lecture peut échouer en cours de route."),
        "completeness.missing.none": ("Aucune valeur manquante dans {count:n} colonnes.", None),
        "completeness.missing.low": ("Au plus {share:pct} de valeurs manquantes, dans « {worst} ».", None),
        "completeness.missing.high": (
            "{count:n} {count:s|colonne a|colonnes ont} au moins 5 % de valeurs manquantes. La plus touchée est « {worst} », à {share:pct}.",
            "Décidez de leur traitement avant l’entraînement : supprimer, imputer, ou ajouter un indicateur d’absence."),
        "completeness.missing.empty": (
            "Entièrement vides : {names:list}.",
            "Supprimez ces colonnes, ou vérifiez si l’export a perdu leur contenu."),
        "completeness.constant.none": ("Aucune colonne ne répète une valeur unique.", None),
        "completeness.constant.found": (
            "Une seule valeur partout dans : {names:list}.",
            "Une colonne constante n’apporte aucun signal. Supprimez-la, ou vérifiez si ces lignes ne sont qu’une tranche des données."),
        "completeness.constant.too_small": ("Il y a trop peu de lignes pour conclure.", None),
        "completeness.bounds.none": ("Aucun minimum ni maximum ne ressemble à un code comme 9999 ou -999.", None),
        "completeness.bounds.found": (
            "Le minimum ou le maximum vaut exactement {value:n} dans : {names:list}. C’est souvent un plafond ou un code de valeur manquante.",
            "Regardez les lignes concernées. S’il s’agit d’un code, remplacez-le par null avant tout calcul."),
        "completeness.bounds.no_numbers": ("Aucune colonne numérique à examiner.", None),
        "completeness.labels.ok": ("Dans « {name} », la plus grande classe pèse {ratio:n} fois la plus petite.", None),
        "completeness.labels.imbalanced": (
            "Dans « {name} », « {top} » apparaît {ratio:n} fois plus que « {low} ».",
            "Utilisez des splits stratifiés et des métriques par classe. L’exactitude seule paraîtra meilleure qu’elle ne l’est."),
        "completeness.labels.unlabeled": (
            "« {name} » compte {count:n} lignes sans étiquette ({share:pct}).",
            "Écartez les lignes étiquetées -1 avant d’entraîner ou d’évaluer."),
        "sample.duplicates.none": ("Aucun doublon exact parmi {sampled:n} lignes échantillonnées.", None),
        "sample.duplicates.found": (
            "{count:n} des {sampled:n} lignes échantillonnées {count:s|répète|répètent} exactement une ligne précédente de l’échantillon.",
            "Dédupliquez le split entier, et vérifiez qu’aucun doublon n’est à la fois dans train et test."),
        "sample.duplicates.not_comparable": (
            "Les lignes contiennent des images, du son ou du texte tronqué : la comparaison ne serait pas fiable ici.", None),
        "sample.empty.none": ("Chaque colonne a au moins une valeur dans l’échantillon.", None),
        "sample.empty.found": (
            "Aucune valeur dans les {sampled:n} lignes échantillonnées pour : {names:list}.",
            "Vérifiez la colonne entière. Elle peut être vide, ou remplie seulement dans certains fichiers."),
        "sample.types.none": ("Les {sampled:n} lignes échantillonnées respectent les types déclarés.", None),
        "sample.types.found": (
            "{count:n} {count:s|valeur échantillonnée ne respecte|valeurs échantillonnées ne respectent} pas le type déclaré dans : {names:list}.",
            "Comparez le schéma aux fichiers sources, puis convertissez ou corrigez ces colonnes."),
        "sample.mixed.none": ("Aucune colonne de texte ne semble numérique dans l’échantillon.", None),
        "sample.mixed.numbers": (
            "Stockées en texte mais numériques dans l’échantillon : {names:list}.",
            "Convertissez-les en type numérique, sauf s’il s’agit d’identifiants."),
        "sample.mixed.mixed": (
            "Nombres et mots se mélangent dans : {names:list}.",
            "Vérifiez si deux formats ont été fusionnés. Si oui, analysez-les séparément."),
        "sample.placeholders.symbol_only": (
            "La seule colonne de texte contient des symboles boursiers, où « NA » peut être un vrai titre.", None),
        "sample.placeholders.none": ("Ni « N/A », ni « ? », ni texte vide dans l’échantillon.", None),
        "sample.placeholders.found": (
            "{count:n} {count:s|valeur échantillonnée ressemble|valeurs échantillonnées ressemblent} à des absences déguisées ({tokens:list}) dans : {names:list}.",
            "Convertissez-les en null. Les statistiques officielles les comptent comme de vraies valeurs."),
        "sample.encoding.none": ("Aucun caractère corrompu dans l’échantillon.", None),
        "sample.encoding.found": (
            "{count:n} des {sampled:n} lignes échantillonnées {count:s|contient|contiennent} des caractères corrompus, dans : {names:list}.",
            "Décodez à nouveau la source en UTF-8, ou réparez le texte avec un outil comme ftfy."),
        "sample.emails.none": ("Aucun motif d’adresse e-mail dans l’échantillon.", None),
        "sample.emails.found": (
            "{count:n} des {sampled:n} lignes échantillonnées {count:s|contient|contiennent} un motif d’adresse e-mail, dans : {names:list}.",
            "Vérifiez s’il s’agit de données personnelles, puis masquez-les ou documentez leur présence."),
        "market.range.none": ("Vrai pour les {sampled:n} barres échantillonnées.", None),
        "market.range.found": (
            "{count:n} des {sampled:n} barres échantillonnées {count:s|enfreint|enfreignent} la règle.",
            "Examinez ces barres. Causes fréquentes : ticks erronés, ajustements mélangés ou colonnes inversées."),
        "market.range.unavailable": ("Aucune barre échantillonnée n’a ses quatre prix.", None),
        "market.positive.none": ("Vrai pour les {sampled:n} barres échantillonnées.", None),
        "market.positive.found": (
            "{count:n} des {sampled:n} barres échantillonnées {count:s|a|ont} un prix nul ou négatif.",
            "Rare mais possible pour certains contrats à terme. Sinon, traitez ces barres comme erronées."),
        "market.volume.none": ("Vrai pour les {sampled:n} barres échantillonnées. {zero:n} {zero:s|a|ont} un volume nul.", None),
        "market.volume.found": ("{count:n} des {sampled:n} barres échantillonnées {count:s|a|ont} un volume négatif.", "Corrigez ou supprimez ces barres."),
        "market.volume.no_column": ("Il n’y a pas de colonne de volume.", None),
        "market.volume.unavailable": ("Aucune barre échantillonnée n’a de volume.", None),
        "market.keys.none": ("Aucune répétition de {key:list} parmi {sampled:n} barres échantillonnées.", None),
        "market.keys.found": (
            "{count:n} des {sampled:n} barres échantillonnées {count:s|répète|répètent} un couple {key:list} déjà vu.",
            "Gardez une barre par clé. Les répétitions faussent les rendements et le volume."),
        "market.keys.no_column": ("Il n’y a pas de colonne d’horodatage.", None),
        "market.order.none": ("Vrai pour les {sampled:n} paires voisines de l’échantillon.", None),
        "market.order.found": (
            "{count:n} des {sampled:n} paires voisines {count:s|recule|reculent} dans le temps.",
            "Triez par instrument puis par date avant de créer des fenêtres, sinon le futur fuite dans le passé."),
        "market.order.unavailable": ("L’échantillon ne contient pas de barres voisines du même instrument.", None),
        "market.beyond.always": (
            "Non examinés : trous, ajustements de splits et dividendes, titres radiés, accord avec un flux de bourse.",
            "Comparez quelques titres à une source de référence avant tout backtest."),
        "docs.license.ok": ("Déclarée : {license}.", None),
        "docs.license.missing": (
            "Les métadonnées de la fiche ne déclarent aucune licence. Cela ne dit pas si la réutilisation est permise.",
            "Demandez à l’auteur ou, si c’est votre dataset, ajoutez un champ license aux métadonnées."),
        "docs.license.vague": (
            "La licence est déclarée « {license} », ce qui ne dit pas ce qui est permis.",
            "Cherchez les conditions réelles sur la page du dataset ou demandez à l’auteur."),
        "docs.license.file_only": (
            "Un fichier de licence existe, mais les métadonnées ne la déclarent pas.",
            "Lisez ce fichier. Si c’est votre dataset, ajoutez le champ license pour que les outils la trouvent."),
        "docs.license.text_only": (
            "Le README mentionne une licence, mais les métadonnées n’en déclarent aucune.",
            "Lisez le README. Si c’est votre dataset, ajoutez le champ license pour que les outils la trouvent."),
        "docs.readme.ok": ("Le README contient {words:n} mots.", None),
        "docs.readme.short": ("Le README ne contient que {words:n} mots.", "Décrivez les données, leur origine et leur fabrication."),
        "docs.readme.template": (
            "{count:n} {count:s|section du modèle porte|sections du modèle portent} encore la mention « More Information Needed ».",
            "Remplissez ces sections ou supprimez-les."),
        "docs.readme.missing": ("Il n’y a pas de README, ou il est vide.", "Ajoutez une fiche. Hugging Face fournit un modèle."),
        "docs.provenance.ok": ("Le README parle de l’origine des données.", None),
        "docs.provenance.missing": (
            "Aucune mention de l’origine des données n’a été détectée.",
            "Nommez la source d’origine, les dates et la méthode de collecte."),
        "docs.method.ok": ("Le README parle de la préparation des données.", None),
        "docs.method.missing": (
            "Aucune description de la préparation des données n’a été détectée.",
            "Décrivez les filtres, nettoyages et transformations pour que chacun puisse juger les données."),
        "docs.usage.ok": ("Le README montre comment charger les données.", None),
        "docs.usage.missing": ("Aucun exemple de chargement n’a été détecté.", "Ajoutez un court extrait qui charge les données et affiche une ligne."),
        "docs.columns.ok": ("Le README mentionne les {count:n} colonnes.", None),
        "docs.columns.mostly": ("Le README mentionne {found:n} des {count:n} colonnes.", None),
        "docs.columns.missing": (
            "Le README ne mentionne que {found:n} des {count:n} colonnes.",
            "Ajoutez un tableau avec le sens et l’unité de chaque colonne."),
        "docs.columns.no_readme": ("Il n’y a pas de README pour décrire les colonnes.", None),
    },
}


def message(check: dict[str, Any], lang: str) -> tuple[str, str | None]:
    key = f"{check['id']}.{check['variant']}"
    found = MESSAGES[lang].get(key)
    if found is None:
        found = (_NO_SOURCE[lang][check["variant"]], None)
    fmt = _Formatter(lang)
    return tuple(fmt.vformat(t, (), check["params"]) if t else None for t in found)  # type: ignore[return-value]


def scope_text(check: dict[str, Any], report: dict[str, Any], lang: str) -> str:
    """One short phrase: what exactly was this finding based on?"""
    coverage, scope = report["coverage"], check["scope"]
    en = lang == "en"
    if scope == "sample":
        rows = number(coverage["sampled_rows"], lang)
        if coverage["full_read"]:
            return f"All {rows} rows" if en else f"Les {rows} lignes, toutes lues"
        return f"Sample of {rows} rows" if en else f"Échantillon de {rows} lignes"
    if scope == "official_stats":
        if coverage["stats_partial"]:
            rows = compact(coverage["stats_rows"], lang)
            return f"Official statistics, first {rows} rows only" if en else f"Statistiques officielles, {rows} premières lignes seulement"
        return "Official statistics, whole split" if en else "Statistiques officielles, split entier"
    if scope == "footers":
        return "Parquet file footers" if en else "Pieds de fichiers Parquet"
    if scope == "readme":
        return "README, keyword search" if en else "README, recherche de mots-clés"
    if scope == "metadata":
        return "Hugging Face metadata" if en else "Métadonnées Hugging Face"
    return "Nothing read" if en else "Rien n’a été lu"


def localize(report: dict[str, Any], lang: str) -> dict[str, Any]:
    """Return a copy of the report with sentences in the requested language."""
    lang = pick_lang(lang)
    checks = []
    for check in report["checks"]:
        finding, advice = message(check, lang)
        checks.append({
            **check,
            "title": TITLES[lang][check["id"]],
            "finding": finding,
            "advice": advice,
            "basis": scope_text(check, report, lang),
        })
    return {**report, "lang": lang, "checks": checks}
