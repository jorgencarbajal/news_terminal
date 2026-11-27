import numpy as np
import pandas as pd

# csv with manual labeling
LABELS_PATH = "data/derived/labels/label_sample__v1.csv"
# article id and tags
TAGS_PATH = "data/derived/article_tags__rules_v1.parquet"
# main clean file with one row per article
CLEAN_PATH = "data/derived/articles_clean__clean_v1.parquet"
# headline hash and scores
SCORES_PATH = "data/derived/finbert_scores__ProsusAI-finbert__fp32.parquet"

LABELS = ["template", "halt", "rating", "earnings", "macro", "company", "other"]
SENTS = ["pos", "neg", "neu"]

# read the manual labeling into df
labels = pd.read_csv(LABELS_PATH, encoding="utf-8-sig", usecols=["id", "headline", "my_label", "my_sent"])

# confirm that there are no typos in the manual labeling
bad = ~labels["my_label"].isin(LABELS) | ~labels["my_sent"].isin(SENTS)
if bad.any():
    raise SystemExit(f"Invalid labels:\n{labels[bad]}")

# read the tags into df, merge manual work and the tags
tags = pd.read_parquet(TAGS_PATH)
# add a group column that will use the automated tags to define each headline (first matching tag wins and order matters)
tags["group"] = np.select(
    [tags["is_template"], tags["is_halt"], tags["is_rating"], tags["is_earnings"]],
    ["template", "halt", "rating", "earnings"],
    default="untagged",
)
labels = labels.merge(tags, on="id")

# clean df of the data, scores as well
clean = pd.read_parquet(CLEAN_PATH, columns=["id", "headline_hash"])
scores = pd.read_parquet(SCORES_PATH, columns=["headline_hash", "p_pos", "p_neg", "p_neu"])
# join on id then headline hash
labels = labels.merge(clean, on="id").merge(scores, on="headline_hash")
# turn finberts 3 probabilities into one word "pos, neg, neu"
labels["finbert_sent"] = labels[["p_pos", "p_neg", "p_neu"]].idxmax(axis=1).str.removeprefix("p_")

# create the confusion matrix and print
confusion = pd.crosstab(labels["group"], labels["my_label"])
confusion = confusion.reindex(index=LABELS[:4] + ["untagged"], columns=LABELS, fill_value=0)
print("rules' group (rows) vs my label (columns):")
print(confusion)

# weights is a series with the index of the group and its value counts
weight = tags["group"].value_counts() / labels["group"].value_counts()
# map those groups to there respective weights
labels["weight"] = labels["group"].map(weight)

print("tag accuracy (precision from the sample, recall weighted to real group sizes):")
for tag in LABELS[:4]:
    in_group = labels["group"] == tag
    is_label = labels["my_label"] == tag
    hits = in_group & is_label
    precision = hits.sum() / in_group.sum()
    recall = labels.loc[hits, "weight"].sum() / labels.loc[is_label, "weight"].sum()
    print(f"  {tag:9} precision {precision:.0%} ({hits.sum()}/{in_group.sum()})   recall {recall:.0%}")

labels["agree"] = labels["my_sent"] == labels["finbert_sent"]
overall = (labels["agree"] * labels["weight"]).sum() / labels["weight"].sum()
print(f"FinBERT agrees with me on {overall:.0%} of headlines (weighted to real group sizes)")
print(labels.groupby("group")["agree"].agg(["mean", "size"]).round(2))
print(pd.crosstab(labels["my_sent"], labels["finbert_sent"]).reindex(index=SENTS, columns=SENTS, fill_value=0))