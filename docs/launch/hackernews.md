# Hacker News

**Title:** Show HN: DatasetDoctor – Check a Hugging Face dataset without downloading it

**URL:** https://huggingface.co/spaces/DissidentAI/DatasetDoctor

**First comment**

Hi HN. I built this because my first hour with any new dataset was always the same notebook: look for nulls written as "?", capped columns, duplicates, files that disagree on types.

DatasetDoctor does that first look on public Hugging Face datasets with a fixed budget: at most 1,000 rows, 12 MB, 60 requests and 30 seconds. It uses the statistics Hugging Face already computes and reads 10 evenly spaced windows of 100 rows. For most small datasets, those rows come straight from the right Parquet row groups with range requests. For huge files it uses the row API instead. On a dataset of 7.69 billion rows (87.7 GB) that comes to about 220 KB.

The part I spent the most time on is being clear about what was not checked. The bar at the top is the whole split, and only what was read is lit. For that dataset, the official statistics turn out to cover only the first 7% of rows, which is easy to miss. Results are pass, warning, not checked or error, and there is no quality score, because I do not think a sample can support one.

Known weak points: windows of consecutive rows are not a random sample, documentation checks are keyword searches, and Hugging Face rate limits its row API per address, so many huge datasets at once can give partial reports.

The backend is Python (FastAPI, PyArrow for the Parquet side), the frontend is React without a chart library. MIT licensed: https://github.com/DissidentAI/DatasetDoctor

I would like to know which checks you run by hand that are missing here.
