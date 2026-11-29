"""Exploratory: watch the story grow in the weeks before each event.

For each event, fit ONE BERTopic model on the `core` headlines of an ~8-week
window that ends just after the event, using the precomputed MiniLM embeddings
(no re-embedding). One model per event keeps topic IDs fixed across the weeks,
so each topic's weekly share of headlines can be followed over time.

The topics plotted are the 5 that pulled the index down most in the event's
final stretch (from a week before the event day to the end of the window):
headline count x how far the topic's tone sits below the window's average.
Picking by size instead was dominated by routine topics (biotech trial press
releases, executive hires) that are big every week. Their weekly share is drawn
across the whole window to see whether the story was already growing.

Caveat: each model is fit on the whole window, including the crisis, so the
topic definitions use hindsight. Fine for explaining what happened; it is not a
prediction.

Outputs:
- data/derived/topics/event_topics__<event>__v1.parquet: one row per topic
  (keywords, size, mean sentiment, example headlines). Has headlines, so it
  stays out of git.
- figures/event_topics__v1.png: top row = weekly share of the top 5 topics,
  bottom row = the `core` index (5-session average) for the same window.

Run from the repo root:
    uv run python scripts/event_topics.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from bertopic import BERTopic
from hdbscan import HDBSCAN
from sklearn.feature_extraction.text import CountVectorizer
from umap import UMAP

ARTICLES_PATH = "data/derived/articles_clean__clean_v1.parquet"
TAGS_PATH = "data/derived/article_tags__rules_v1.parquet"
SCORES_PATH = "data/derived/finbert_scores__ProsusAI-finbert__fp32.parquet"
EMB_PATH = "data/derived/embeddings__all-MiniLM-L6-v2.npy"
EMB_HASHES_PATH = "data/derived/embeddings__all-MiniLM-L6-v2__hashes.parquet"
INDEX_PATH = "data/derived/daily_index__v1.parquet"
TOPICS_DIR = Path("data/derived/topics")
# v1: top 5 topics picked by size
# FIG_PATH = "figures/event_topics__v1.png"
# v2: top 5 topics picked by how much they pulled the index down
FIG_PATH = "figures/event_topics__v2.png"

# (name, short name for files, window start, window end, event day)
EVENTS = [
    ("COVID crash", "covid", "2020-01-21", "2020-03-20", "2020-03-16"),
    ("SVB collapse", "svb", "2023-02-01", "2023-03-24", "2023-03-10"),
    ("April 2025 tariffs", "tariffs", "2025-02-10", "2025-04-11", "2025-04-03"),
]
TOP_N = 5
TOPIC_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
INDEX_COLOR = "#00b894"

# --- load core headlines with their sentiment -------------------------------
articles = pd.read_parquet(
    ARTICLES_PATH, columns=["id", "headline", "headline_hash", "session_date", "session_complete"]
)
articles = articles[articles["session_complete"]]
tags = pd.read_parquet(TAGS_PATH, columns=["id", "is_halt", "is_rating", "is_earnings", "is_template"])
df = articles.merge(tags, on="id", how="left", validate="one_to_one")
df = df[~(df["is_template"] | df["is_halt"] | df["is_rating"] | df["is_earnings"])]

scores = pd.read_parquet(SCORES_PATH, columns=["headline_hash", "p_pos", "p_neg"])
df = df.merge(scores, on="headline_hash", how="left", validate="many_to_one")
df["art_score"] = df["p_pos"] - df["p_neg"]

# --- embeddings: memory-mapped, looked up by headline_hash ------------------
emb = np.load(EMB_PATH, mmap_mode="r")
emb_hashes = pd.read_parquet(EMB_HASHES_PATH, columns=["headline_hash"])["headline_hash"]
emb_row = pd.Series(np.arange(len(emb_hashes)), index=emb_hashes.values)

# --- the core index, smoothed for the chart ---------------------------------
idx = pd.read_parquet(INDEX_PATH)
idx = idx[~idx["drop_late"] & (idx["variant"] == "core")].set_index("session_date")
index_smooth = idx["index_0_100"].rolling(5).mean()

TOPICS_DIR.mkdir(parents=True, exist_ok=True)
fig, axes = plt.subplots(2, 3, figsize=(16, 8), sharex="col",
                         gridspec_kw={"height_ratios": [2, 1]})

for col, (title, slug, start, end, day) in enumerate(EVENTS):
    window = df[(df["session_date"] >= start) & (df["session_date"] <= end)].reset_index(drop=True)
    docs = window["headline"].tolist()
    vectors = np.asarray(emb[emb_row.loc[window["headline_hash"]].values])

    # fixed settings so the run is repeatable
    model = BERTopic(
        umap_model=UMAP(n_neighbors=15, n_components=5, min_dist=0.0, metric="cosine", random_state=42),
        hdbscan_model=HDBSCAN(min_cluster_size=30, metric="euclidean", cluster_selection_method="eom"),
        vectorizer_model=CountVectorizer(stop_words="english", ngram_range=(1, 2), min_df=5),
    )
    topics, _ = model.fit_transform(docs, embeddings=vectors)
    window["topic"] = topics

    # one row per topic: keywords, size, mean sentiment, example headlines
    info = model.get_topic_info()[["Topic", "Name", "Count"]].rename(
        columns={"Topic": "topic", "Name": "name", "Count": "size"}
    )
    info["keywords"] = info["topic"].apply(lambda t: ", ".join(w for w, _ in model.get_topic(t)[:4]))
    info["mean_score"] = info["topic"].map(window.groupby("topic")["art_score"].mean())
    info["examples"] = info["topic"].map(
        window.groupby("topic")["headline"].apply(lambda h: " | ".join(h.head(3)))
    )
    info.to_parquet(TOPICS_DIR / f"event_topics__{slug}__v1.parquet", index=False)

    # v1: the 5 biggest topics in the final stretch (a week before the event to the end)
    # dominated by routine topics (biotech trials) that are big every week
    # final = window[(window["session_date"] >= pd.Timestamp(day) - pd.Timedelta(days=7)) & (window["topic"] != -1)]
    # top = final["topic"].value_counts().head(TOP_N).index.tolist()

    # v2: topics that pulled the index down most in the final stretch (a week before
    # the event to the end): headline count x how far their tone sits below the
    # window's average. Routine upbeat topics (biotech trials, dividends) drop out.
    final = window[(window["session_date"] >= pd.Timestamp(day) - pd.Timedelta(days=7)) & (window["topic"] != -1)]
    final_stats = final.groupby("topic")["art_score"].agg(["size", "mean"])
    pull = final_stats["size"] * (final_stats["mean"] - window["art_score"].mean())
    top = pull.nsmallest(TOP_N).index.tolist()

    # weekly share of all core headlines (outliers included in the total)
    window["week"] = window["session_date"].dt.to_period("W-FRI").dt.end_time.dt.normalize()
    weekly = pd.crosstab(window["week"], window["topic"], normalize="index")

    print(f"\n{title}: {len(window):,} headlines, {len(info) - 1} topics, "
          f"{(window['topic'] == -1).mean():.0%} outliers")
    print(info[info["topic"].isin(top)][["topic", "keywords", "size", "mean_score"]].round(3).to_string(index=False))

    ax = axes[0, col]
    for topic, color in zip(top, TOPIC_COLORS):
        label = info.loc[info["topic"] == topic, "keywords"].iloc[0]
        ax.plot(weekly.index, weekly[topic] * 100, color=color, linewidth=2, marker="o", label=label)
    ax.axvline(pd.Timestamp(day), color="black", linestyle="--", linewidth=1)
    ax.set_title(title)
    ax.legend(loc="upper left", fontsize=7)

    ax = axes[1, col]
    ax.plot(index_smooth.loc[start:end].index, index_smooth.loc[start:end], color=INDEX_COLOR, linewidth=2)
    ax.axhline(50, color="gray", linewidth=1)
    ax.axvline(pd.Timestamp(day), color="black", linestyle="--", linewidth=1)
    ax.set_ylim(0, 100)
    ax.tick_params(axis="x", rotation=45)

axes[0, 0].set_ylabel("Share of core headlines that week (%)")
axes[1, 0].set_ylabel("Core index (5-session avg)")
fig.tight_layout()

Path(FIG_PATH).parent.mkdir(parents=True, exist_ok=True)
fig.savefig(FIG_PATH, dpi=150)
print(f"\nwrote {FIG_PATH} and {TOPICS_DIR}/event_topics__*__v1.parquet")
