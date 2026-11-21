"""Build one Parquet file of every distinct headline and its hash.

Reads all raw Alpaca day files and keeps each distinct headline once, keyed by
the SHA-1 hash of its exact text (no stripping or lowercasing). This file is
the input for the bulk FinBERT and embedding run on Colab.

Run from the repo root:
    uv run python scripts/build_headlines.py
"""

import gzip
import hashlib
import json
from pathlib import Path

import pandas as pd

RAW_DIR = Path("data/raw/alpaca/news")
OUT_PATH = Path("data/derived/headlines/headlines_sha1_exact.parquet")

headlines = {}
article_ids = set()

for path in sorted(RAW_DIR.glob("*/*.json.gz")):
    day = json.load(gzip.open(path, "rt", encoding="utf-8"))
    for page in day["pages"]:
        for article in page["news"]:
            article_ids.add(article["id"])
            text = article["headline"]
            headline_hash = hashlib.sha1(text.encode("utf-8")).hexdigest()
            headlines[headline_hash] = text

df = pd.DataFrame({"headline_hash": list(headlines.keys()), "headline": list(headlines.values())})

OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
df.to_parquet(OUT_PATH, index=False)

print(f"{len(article_ids):,} unique articles")
print(f"{len(df):,} distinct headlines")
print(f"wrote {OUT_PATH} ({OUT_PATH.stat().st_size / 1e6:.1f} MB)")
