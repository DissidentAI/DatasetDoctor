# GitHub

**Repository description**
Check your dataset before you train. Bounded, transparent audits of public Hugging Face datasets, without downloading them.

**Topics**
`huggingface` `datasets` `data-quality` `parquet` `machine-learning` `fastapi` `react` `data-validation`

**Social preview**
`web/public/og.png`

## Release v0.1.0

First public version.

- Up to 30 checks on access, structure, completeness, sampled rows, OHLCV market data and documentation
- At most 1,000 rows, 12 MB, 60 requests and 30 seconds per audit
- Results are pass, warning, not checked or error, each with what it is based on. No global score
- Column explorer built on Hugging Face's official statistics
- JSON, Markdown and PNG exports, shareable links, command line and HTTP API
- English and French

Known limits: findings describe a sample, documentation checks rely on keywords, and Hugging Face can limit the request rate when many very large datasets are checked at once. See `docs/METHODOLOGY.md` and `docs/TESTING.md`.

Good first contributions: a check you wish you had, a README wording that is missed, a dataset that gives a wrong warning.
