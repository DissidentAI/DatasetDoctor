# Reddit

## r/MachineLearning

**Title:** [P] DatasetDoctor: a quick audit of any public Hugging Face dataset, without downloading it

I kept writing the same notebook every time I picked up a new dataset, so I turned it into a small open source tool.

You give it a Hugging Face dataset. It combines the statistics the Hub already publishes with a sample of 1,000 evenly spaced rows, and compares the schemas of a few Parquet files. Then it reports things like values written as `?` instead of null, columns capped at 99999, neighbouring duplicates, schema drift between files, or a card with no license or provenance.

An example on Adult Census Income: the official statistics report no missing value at all, but the sample finds 154 `?` in workclass, occupation and native.country. It also points out that capital.gain tops out at exactly 99,999.

What it does not do: it does not certify anything. It reads at most 12 MB, shows which rows it read, separates "pass" from "not checked", and gives no overall score. Duplicates outside the sample stay invisible.

Demo: https://huggingface.co/spaces/DissidentAI/DatasetDoctor
Code (MIT): https://github.com/DissidentAI/DatasetDoctor

I am the author. I would really like to hear about false positives, and about checks you do by hand today.

## r/datasets

**Title:** I made a free tool that checks a Hugging Face dataset before you download it

It reads a small sample and the public statistics, then lists what looks odd and what the dataset card does not say (license, source, how it was made). No account needed. It says how much of the dataset it read, and it does not give a score.

If you publish datasets, it also works as a checklist for your own card. Mine did not pass everything.

Demo: https://huggingface.co/spaces/DissidentAI/DatasetDoctor
Code (MIT): https://github.com/DissidentAI/DatasetDoctor

I am the author. Feedback is welcome, especially on wrong warnings.
