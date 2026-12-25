# Methodology

## Results

| Result | Meaning |
| --- | --- |
| Pass | The check ran and found nothing in the data it read. |
| Warning | The check found something worth a look. It may be legitimate. |
| Not checked | The input does not exist, needs a login, does not apply, or exceeds DatasetDoctor's own limits. |
| Error | The check should have run, but Hugging Face timed out, limited the rate or gave an unreadable answer. |

These results are never combined into a score.

## Sources

| Source | Used for |
| --- | --- |
| `huggingface.co/api/datasets/{id}` | Card metadata, license, revision, file names |
| `huggingface.co/datasets/{id}/raw/main/README.md` | Documentation checks |
| `/splits`, `/size`, `/info`, `/is-valid`, `/parquet` | Subsets, row counts, schema, coverage, file list |
| `/statistics` | Missing values, constants, bounds, label balance, charts |
| Parquet footers, by HTTP range request | Schema consistency, row groups, compression |
| Parquet row groups, by HTTP range request | Row sample, when this costs 5 MB or less |
| `/rows`, or `/first-rows` as a last resort | Row sample otherwise |

## Sample

- A split of 1,000 rows or fewer is read in full, and the report says so.
- Otherwise, 10 windows of 100 consecutive rows are read at evenly spaced positions, first and last rows included.
- Consecutive rows make it possible to see neighbouring duplicates and time order. They are not a random sample, so no rate is extrapolated to the whole dataset.
- Rows come straight from Parquet when the split has at most 3 files, holds no images or audio, and the row groups needed weigh 5 MB or less. Both paths return the same rows.
- With the row API, windows get shorter when rows are heavy, to stay within the byte budget.
- The row API blocks an address that asks too fast. All audits of one server share a pace of 30 calls per minute, and pause after a refusal: 4 seconds, then 8, then 16.
- Refused windows are read from Parquet if the budget allows, then asked again. What is still missing is marked as not read.

## Checks

**Access.** Public or gated. Whether the viewer covers the dataset, or only its first rows.

**Structure.** Failed subsets. Row count, exact or estimated. Column names that differ only by case, leftover index columns. Parquet files. Columns and types compared across the first, middle and last files.

**Completeness, from official statistics.**
- Missing values: warning from 5% in a column, or when a column is empty.
- Constant columns.
- Suspicious bounds: a minimum or maximum made only of nines, such as 9999 (four digits or more) or -999 (two digits or more when negative).
- Label balance: warning when the largest class is at least 10 times the smallest, or when rows have no label.

**Row sample.**
- Exact duplicates. Skipped when rows contain images or audio. Rows with truncated text are left out.
- Columns with no value in the sample.
- Values that do not match the declared type.
- Text columns where at least 95% of values are numbers, or where 10% to 95% are. Values with leading zeros, such as postal codes, are treated as text.
- Disguised gaps: empty text, `?`, `N/A`, `null`, `unknown` and similar. Ticker columns are skipped, because `NA` is a real ticker.
- Garbled characters typical of a wrong encoding.
- Text shaped like an email address. Only counts and row numbers are reported.

**OHLCV rules,** only when numeric open, high, low and close columns exist.
- High is at least open, close and low. Low is at most open and close. A tolerance of 1e-9 absorbs rounding.
- Prices above zero, volume not negative.
- One bar per ticker and timestamp. Neighbouring bars of the same ticker in time order.
- Always listed as not checked: gaps, adjustments, delisted instruments and agreement with an exchange feed.

**Documentation.** License in the metadata, README length, unfilled template sections, provenance, methodology, loading example, and the share of columns mentioned in the README.
