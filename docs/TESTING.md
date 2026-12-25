# What was tested

Measured on 24 and 25 December 2026, on Windows 11 with Python 3.14, Node 26 and Chrome.

## Automated tests

| Suite | Command | Result |
| --- | --- | --- |
| Python, offline | `pytest` | 122 passed |
| Python, real API | `pytest -m live` | 4 passed |
| Web | `npm --prefix web test` | 6 passed |

The offline suite runs against a simulated Hugging Face. It covers invalid and hostile addresses, private and gated datasets, missing or pending statistics, no license, no README, timeouts, rate limits, a 7.69 billion row dataset, an empty dataset, the byte budget, a server that ignores range requests, redirects to other hosts, and inputs built to slow down text matching.

## Real datasets

One run each, in this order, within one minute.

| Dataset | Declared size | Rows read | Transferred | Requests | Time | Pass / warning / not checked / error |
| --- | --- | --- | --- | --- | --- | --- |
| DissidentAI/OHLCV-1m-PARQUET_1992_2026_MARKET_DATA | 87.7 GB | 1,000 | 220 KB | 24 | 1.7 s | 23 / 4 / 2 / 0 |
| scikit-learn/adult-census-income | 530 KB | 1,000 | 97 KB | 20 | 1.5 s | 19 / 5 / 0 / 0 |
| stanfordnlp/imdb | 83.4 MB | 1,000 | 629 KB | 20 | 1.7 s | 17 / 6 / 1 / 0 |
| ylecun/mnist | 18.2 MB | 1,000 | 817 KB | 22 | 2.9 s | 16 / 2 / 6 / 0 |
| HuggingFaceFW/fineweb | 108 TB | 900, rate limited | 1.9 MB | 26 | 10.3 s | 19 / 3 / 1 / 0 |
| allenai/c4 | 239 GB converted | 73, rate limited | 2.1 MB | 24 | 8.1 s | 19 / 3 / 1 / 0 |
| bigcode/the-stack (gated) | not public | 0 | 48 KB | 2 | 0.4 s | 0 / 2 / 21 / 0 |

`nobody-xyz/does-not-exist-123` stops with "No public dataset with this name".

The two rate-limited runs show a real constraint: several large audits in a row exceed what Hugging Face allows an anonymous address. The reports said so.

## Interface

Checked in Chrome at 390, 1280 and 1440 pixels wide: no horizontal overflow and no console error. Every text met the WCAG AA contrast ratio on the landing page and one report. All controls have a name and visible keyboard focus. With reduced motion, only a short fade remains.

| Measure | Result |
| --- | --- |
| Largest contentful paint, desktop, landing / report | 0.2 s / 0.4 s |
| Largest contentful paint, simulated slow phone | 1.2 s, 223 KB transferred |
| Layout shift, landing / report | 0.002 / 0.088 |
| Frame time during a live check | median 5.5 ms, 95th percentile 6.1 ms |

## Not tested

- **The Docker image was not built.** Docker Desktop does not start on the test machine. The Space folder was instead installed and built from scratch elsewhere, then started with the settings of the Dockerfile. Linux packages exist for every dependency with Python 3.13. The CI workflow builds the image.
- Deployment on Hugging Face Spaces, and link previews on X, Reddit and LinkedIn, which need a public address.
- Safari, Firefox and screen readers.
