# Hugging Face post

**Check your dataset before you train**

I made DatasetDoctor, a free Space that takes a first look at any public dataset on the Hub.

You paste a dataset name. In a few seconds it reads the official statistics, 1,000 evenly spaced rows and a few Parquet footers, then tells you what it found: disguised missing values, suspicious limits, duplicates, schema differences between files, gaps in the dataset card.

Two choices I care about:

- It shows what it did not look at. On my own 7.69 billion row dataset, it reads 220 KB out of 87.7 GB, and the report says so on the first line.
- There is no score. A pass only means nothing was found in what was read.

It also flags problems on my own dataset, which is fair.

Try it: https://huggingface.co/spaces/DissidentAI/DatasetDoctor
Code (MIT): https://github.com/DissidentAI/DatasetDoctor

Which check would have saved you time on your last dataset?

*Attach `docs/media/demo.mp4`.*
