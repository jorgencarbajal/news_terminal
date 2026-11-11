# News Terminal

## What this is

A daily fear/greed index (0–100) built from financial news headlines.

Each day, headlines are scored for sentiment and grouped into topics. The sentiment becomes the index. The topics explain it, e.g., "today is 28 (fear), and most of that fear came from tariff news."

This started as a final project for a data analysis class and is the base for a feature in a future SPY trading model.

## The question

**Is news correlated with market fear (VIX), and does it move first?**

We compare daily changes in the index to daily changes in the VIX using Pearson correlation, both on the same day and with the news shifted a few days earlier.

## How it works

```text
historical + live headlines
   -> clean and dedupe
   -> sentiment per headline (FinBERT)
   -> topics per day (embeddings + clustering)
   -> LLM writes a label and summary per topic
   -> daily fear/greed index
   -> analysis + website
```

## Stack

- Python, Postgres + pgvector (on kepler)
- sentence-transformers, BERTopic (UMAP + HDBSCAN), FinBERT
- pandas, scipy, Jupyter
- LLM API for summaries (local model later)
- Website on markets.jorgecarbajal.dev
