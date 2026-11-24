"""
The purpose of this script is to ensure the sentiment and tagging is accurate. FinBERT was trained on Financial PhraseBank sentences.
"""
from pathlib import Path

import numpy as np
import pandas as pd

CLEAN_PATH = "data/derived/articles_clean__clean_v1.parquet"
TAGS_PATH = "data/derived/article_tags__rules_v1.parquet"
OUT_PATH = Path("data/derived/labels/label_sample__v1.csv")

# the different proportions to draw from
PER_YEAR_TAGGED = 3
PER_YEAR_UNTAGGED = 7
SEED = 105

if OUT_PATH.exists():
    raise SystemExit("Label sample already exists. Bump the version instead of overwriting.")

# read five columns from the clean table into a df
clean = pd.read_parquet(CLEAN_PATH, columns=["id", "session_date", "session_complete", "headline"])
tags = pd.read_parquet(TAGS_PATH)
# join them on id
articles = clean.merge(tags, on="id")

# ensure that each article belong to only one group since an article can have two tags...
articles["group"] = np.select(
    [articles["is_template"], articles["is_halt"], articles["is_rating"], articles["is_earnings"]],
    ["template", "halt", "rating", "earnings"],
    default="untagged",
)

# keep only the rows of articles where the session complete is true
articles = articles[articles["session_complete"]]
# add a year column
articles["year"] = articles["session_date"].dt.year

# draw samples from the tagged and untagged sets
is_tagged = articles["group"] != "untagged"
tagged = articles[is_tagged].groupby(["group", "year"]).sample(n=PER_YEAR_TAGGED, random_state=SEED)
untagged = articles[~is_tagged].groupby("year").sample(n=PER_YEAR_UNTAGGED, random_state=SEED)

# combine the samples, shuffle, and add the additional labeling columns
sample = pd.concat([tagged, untagged]).sample(frac=1, random_state=SEED)
sample = sample[["id", "session_date", "headline"]]
sample["my_label"] = ""
sample["my_sent"] = ""

OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
sample.to_csv(OUT_PATH, index=False, encoding="utf-8-sig")
print(f"wrote {len(sample)} rows to {OUT_PATH}")