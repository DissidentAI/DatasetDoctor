# What was tested

Measured on 24 and 25 December 2026, on Windows 11 with Python 3.14, Node 26 and Chrome.

## Automated tests

| Suite | Command | Result |
| --- | --- | --- |
| Python, offline | `pytest` | 135 passed |
| Python, real API | `pytest -m live` | 4 passed |
| Web | `npm --prefix web test` | 6 passed |

The [first CI run](https://github.com/DissidentAI/DatasetDoctor/actions/runs/51695050380), on Linux, also passed: offline tests with Python 3.11 and 3.13, web tests and build, and the Docker image, which was built, started and answered its health check.

The offline suite runs against a simulated Hugging Face. It covers invalid and hostile addresses, private and gated datasets, missing or pending statistics, no license, no README, timeouts, rate limits, a 7.69 billion row dataset, an empty dataset, the byte budget, a server that ignores range requests, damaged files, redirects to other hosts, and inputs built to slow down text matching.

Both ways of reading rows, straight from Parquet and through the row API, returned identical rows on `scikit-learn/adult-census-income` and `openai/gsm8k`.

## Real datasets

Audits run on the public Space. The last six columns come from the reports.

| Dataset | Declared size | Rows read | Transferred | Requests | Time | Pass / warning / not checked / error |
| --- | --- | --- | --- | --- | --- | --- |
| DissidentAI/OHLCV-1m-PARQUET_1992_2026_MARKET_DATA | 87.7 GB | 1,000 | 236 KB | 24 | 0.9 s | 24 / 3 / 2 / 0 |
| scikit-learn/adult-census-income | 530 KB | 1,000 | 201 KB | 30 | 0.3 s | 19 / 5 / 0 / 0 |
| stanfordnlp/imdb | 83.4 MB | 1,000 | 635 KB | 20 | 0.4 s | 17 / 6 / 1 / 0 |
| openai/gsm8k | 5.89 MB | 1,000 | 2.37 MB | 26 | 0.6 s | 20 / 2 / 1 / 0 |
| fancyzhx/ag_news | 19.8 MB | 1,000 | 2 MB | 36 | 0.5 s | 19 / 4 / 1 / 0 |
| rajpurkar/squad | 16.3 MB | 1,000 | 1.85 MB | 32 | 0.7 s | 18 / 4 / 1 / 0 |
| ylecun/mnist | 18.2 MB | 100, rate limited | 573 KB | 13 | 0.3 s | 16 / 2 / 6 / 0 |
| HuggingFaceFW/fineweb | 108 TB | 65, rate limited | 2.14 MB | 15 | 1.4 s | 19 / 3 / 1 / 0 |
| bigcode/the-stack (gated) | not public | 0 | 48 KB | 2 | 0.4 s | 0 / 2 / 21 / 0 |

`nobody-xyz/does-not-exist-123` stops with "No public dataset with this name".

## Many visitors at once

The first version read every row through Hugging Face's row API, which blocks an address that asks too fast. On the public Space, two of three audits run one after another got only 100 rows.

With the current version, ten different datasets requested at the same moment on the Space were all answered within 2.5 seconds. Eight reports were complete. `ylecun/mnist` (images) and `HuggingFaceFW/fineweb` (108 TB), which still depend on the row API, got a partial sample and said so.

## Interface

Checked in Chrome at 390, 1280 and 1440 pixels wide: no horizontal overflow and no console error. Every text met the WCAG AA contrast ratio on the landing page and one report. All controls have a name and visible keyboard focus. With reduced motion, only a short fade remains.

| Measure | Result |
| --- | --- |
| Largest contentful paint, desktop, landing / report | 0.2 s / 0.4 s |
| Largest contentful paint, simulated slow phone | 1.2 s, 223 KB transferred |
| Layout shift, landing / report | 0.002 / 0.088 |
| Frame time during a live check | median 5.5 ms, 95th percentile 6.1 ms |

## Not tested

- Link previews as X, Reddit and LinkedIn display them. The tags and the card are served correctly.
- Safari, Firefox and screen readers.
