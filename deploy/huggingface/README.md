---
title: DatasetDoctor
emoji: 🩺
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: true
license: mit
short_description: Check your dataset before you train.
tags:
  - datasets
  - parquet
  - data-quality
---

# DatasetDoctor

**Check your dataset before you train.** Paste a public Hugging Face dataset and get a report in a few seconds, without downloading it.

- Reads at most 1,000 rows and 12 MB per audit, whatever the size of the dataset.
- Uses the statistics Hugging Face already computed, and says how much of the dataset they cover.
- Separates pass, warning, not checked and error. There is no global score.
- Exports JSON, Markdown and a PNG card. Every report has a shareable link.

No account, no token, no GPU. Private and gated rows are never read.

Code, method and limits: [github.com/DissidentAI/DatasetDoctor](https://github.com/DissidentAI/DatasetDoctor) (MIT).

Made by DissidentAI. Not affiliated with Hugging Face.
