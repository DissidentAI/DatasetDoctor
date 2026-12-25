![DatasetDoctor: check your dataset before you train](docs/media/banner.png)

# DatasetDoctor

[![Buy me a coffee](https://img.shields.io/badge/Buy_me_a_coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=black)](https://gist.github.com/DissidentAI/13586888094ffe224583055533c2e876)

**[Try it on Hugging Face](https://huggingface.co/spaces/DissidentAI/DatasetDoctor)**, no account needed.

**Check your dataset before you train.** Paste the address of any public Hugging Face dataset and get a readable report in a few seconds, without downloading the dataset.

![A live check of a dataset with 7.69 billion rows](docs/media/demo.gif)

*A live check of [1-Minute OHLCV — U.S. Stock Market](https://huggingface.co/datasets/DissidentAI/OHLCV-1m-PARQUET_1992_2026_MARKET_DATA): 7.69 billion rows, 87.7 GB, 220 KB transferred. [Watch it in full quality](docs/media/demo.mp4) (18 seconds, no sound).*

## Why

Most dataset problems are visible before training: missing values written as `?`, a column capped at 9,999, duplicates sitting next to each other, a card that never says where the data comes from. Finding them usually means downloading the dataset and writing the same notebook again.

DatasetDoctor does that first look for you. It also tells you exactly how little it looked at, because a sample is not a proof.

## What you get

- **A map of what was read.** One bar stands for the whole split. Only the rows that were sampled, and the part covered by official statistics, are lit.
- **Up to 30 checks** on access, structure, completeness, sampled rows, OHLCV market data and documentation. Each one says what it is based on.
- **Four honest results:** pass, warning, not checked, error. There is no global score.
- **Charts** of column types, missing values and distributions, from the statistics Hugging Face already computed.
- **Advice** for every warning, with links to the rows concerned.
- **Exports** in JSON, Markdown and PNG, and a link that reopens the report.
- English and French.

| Report | Columns |
| --- | --- |
| ![Report page](docs/media/report.png) | ![Column explorer](docs/media/columns.png) |

## Run it

With Docker:

```bash
git clone https://github.com/DissidentAI/DatasetDoctor
cd DatasetDoctor
docker build -t datasetdoctor .
docker run --rm -p 7860:7860 datasetdoctor
```

Without Docker, with Python 3.11 or later and Node 22 or later:

```bash
pip install -e .
npm --prefix web ci
npm --prefix web run build
datasetdoctor serve
```

Then open <http://localhost:7860>. No account, token or GPU is needed.

### Command line

The same checks work without the web interface, for example in CI:

```bash
datasetdoctor scikit-learn/adult-census-income
datasetdoctor scikit-learn/adult-census-income --format json -o report.json
datasetdoctor https://huggingface.co/datasets/stanfordnlp/imdb --split test --format png -o card.png
```

### HTTP API

| Address | Returns |
| --- | --- |
| `/api/audit?dataset=owner/name` | The report as JSON |
| `/api/audit/stream?dataset=owner/name` | Live progress, then the report (server-sent events) |
| `/api/report.md`, `/api/report.json`, `/api/card.png` | Exports, same parameters |

Optional parameters: `config`, `split`, `lang=fr`, `refresh=true`. Interactive documentation is at `/api/docs`.

## How it works

1. Read the public card metadata, subsets, row counts, schema, Parquet file list and [official statistics](https://huggingface.co/docs/dataset-viewer/en/statistics).
2. Read the footers of up to 3 Parquet files with HTTP range requests, to compare their schemas.
3. Read 10 evenly spaced windows of 100 rows. When the row groups holding them weigh 5 MB or less, they are read straight from the Parquet file. Otherwise the [dataset viewer API](https://huggingface.co/docs/dataset-viewer/quick_start) returns the rows. Both give the same rows, and the positions are fixed, so the same revision always gives the same sample.
4. Run the checks and say, for each one, whether it used metadata, statistics, the sample or the README.

| Limit per audit | Value |
| --- | --- |
| Rows | 1,000 |
| Data transferred | 12 MB |
| Requests | 60 |
| Time | 30 seconds |

Every rule is described in [docs/METHODOLOGY.md](docs/METHODOLOGY.md). Measurements on real datasets are in [docs/TESTING.md](docs/TESTING.md).

## What it cannot tell you

- **A pass is not a guarantee.** It means nothing was found in what was read. Duplicates or bad values elsewhere stay invisible.
- **Official statistics can be partial.** On very large datasets they cover only the first rows. The report says how many.
- **Documentation checks search for keywords** in English and French. Unusual wording can be missed.
- **A missing license is missing information,** not proof of a violation, and nothing here is legal advice.
- **OHLCV checks are simple consistency rules.** They do not look for gaps, split adjustments or delisted tickers.
- **Hugging Face limits request rates.** All visitors share one pace, and small datasets bypass the limited API. If many very large datasets are checked at once, a report can still be partial. It then says which part is missing.

## Privacy and safety

- Only public data is read. The app never reads or sends a token, even if one is set on the machine.
- Only Hugging Face addresses can be contacted, redirects included. User input is never used as an address.
- Sampled cell values are not included in reports. You get counts and row numbers.
- Reports are cached in memory for one hour. Nothing is written to disk.

## Development

```bash
pip install -e ".[dev]"
pytest                # offline, against a simulated Hugging Face
pytest -m live        # a few real, bounded calls
npm --prefix web test
npm --prefix web run dev   # with `datasetdoctor serve` running
```

Python with FastAPI, httpx, PyArrow and Pillow. React and TypeScript, with no chart or UI library. DuckDB was considered and left out: PyArrow reads the few row groups needed, with a strict byte budget.

To deploy on Hugging Face Spaces, see [docs/DEPLOY.md](docs/DEPLOY.md).

## Related

[ParquetExplorer](https://dissidentai.github.io/ParquetExplorer/), also by DissidentAI, opens the same datasets in a table with SQL. Reports link to it when Parquet files are available.

## License

[MIT](LICENSE) for the code. The bundled Archivo font is under the [SIL Open Font License](src/datasetdoctor/fonts/OFL.txt). Audited datasets keep their own terms. DatasetDoctor is not affiliated with Hugging Face.
