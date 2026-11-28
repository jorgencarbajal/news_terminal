import pandas as pd
from scipy.stats import norm

ARTICLES_PATH = "data/derived/articles_clean__clean_v1.parquet"
TAGS_PATH = "data/derived/article_tags__rules_v1.parquet"
SCORES_PATH = "data/derived/finbert_scores__ProsusAI-finbert__fp32.parquet"
OUT_PATH = "data/derived/daily_index__v1.parquet"
WINDOW = 126

# load the parquet files into dataframes
articles = pd.read_parquet(ARTICLES_PATH, columns=["id", "headline_hash", "session_date", "late_edit", "session_complete"])
articles = articles[articles["session_complete"]]
tags = pd.read_parquet(TAGS_PATH, columns=["id", "is_halt", "is_rating", "is_earnings", "is_template"])
df = articles.merge(tags, on="id", how="left", validate="one_to_one")
scores = pd.read_parquet(SCORES_PATH, columns=["headline_hash", "p_pos", "p_neg"])
df = df.merge(scores, on="headline_hash", how="left", validate="many_to_one")
df["art_score"] = df["p_pos"] - df["p_neg"]


def build_series(d):
    # store things as a daily frame with two columns... score and n_articles
    daily = d.groupby("session_date")["art_score"].agg(score="mean", n_articles="size")

    # rolling mean and std Series
    past_mean = daily["score"].rolling(WINDOW).mean().shift(1)
    past_std = daily["score"].rolling(WINDOW).std().shift(1)

    daily["z"] = (daily["score"] - past_mean) /past_std
    daily["index_0_100"] = norm.cdf(daily["z"]) * 100

    return daily


# create true/false series for the 3 variants
VARIANTS = {
    "all": pd.Series(True, index=df.index),
    "no_templates": ~df["is_template"],
    "core": ~(df["is_template"] | df["is_halt"] | df["is_rating"] | df["is_earnings"])
}

parts = []
for name, mask in VARIANTS.items():
    for drop_late in [False, True]:
        # drop late: whether late edited articles are dropped
        if drop_late:
            keep = mask & ~df["late_edit"]
        else:
            keep = mask
        daily = build_series(df[keep])
        daily["variant"] = name
        daily["drop_late"] = drop_late
        parts.append(daily)

out = pd.concat(parts).reset_index()
out = out[["session_date", "variant", "drop_late", "n_articles", "score", "z", "index_0_100"]]
out.to_parquet(OUT_PATH, index=False)

print(f"wrote {OUT_PATH}: {len(out):,} rows")
print(out.groupby(["variant", "drop_late"])["z"].count())