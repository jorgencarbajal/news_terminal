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

v2 (for the website): 8 events instead of 3 (the 3 presentation events plus 5
of the largest VIX spikes, picked by spike size and news story, not by r), and
the weekly shares behind the chart are saved so the site can draw them.
Same model settings and selection rule as v1, so the 3 original events come out
the same.

Outputs:
- data/derived/topics/event_topics__<event>__v2.parquet: one row per topic
  (keywords, size, mean sentiment, example headlines, pull, top_rank). Has
  headlines, so it stays out of git.
- data/derived/topics/event_topics_weekly__<event>__v2.parquet: one row per
  (week, top-5 topic): week end (Friday), topic, top_rank, keywords, n, share of
  that week's core headlines, mean sentiment that week. No headlines.
- figures/event_topics__v3.png: for each event, weekly share of the top 5
  topics over the `core` index (5-session average) for the same window.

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
# v1: old file name
# TAGS_PATH = "data/derived/article_tags__rules_v1.parquet"
# v2: the file on disk is now named articles_tags__ (same contents)
TAGS_PATH = "data/derived/articles_tags__rules_v1.parquet"
SCORES_PATH = "data/derived/finbert_scores__ProsusAI-finbert__fp32.parquet"
EMB_PATH = "data/derived/embeddings__all-MiniLM-L6-v2.npy"
EMB_HASHES_PATH = "data/derived/embeddings__all-MiniLM-L6-v2__hashes.parquet"
# v1: index with a drop_late column
# INDEX_PATH = "data/derived/daily_index__v1.parquet"
# v2: index from main.ipynb (same values as v1 with late edits kept, no drop_late column)
INDEX_PATH = "data/derived/daily_index__v2.parquet"
TOPICS_DIR = Path("data/derived/topics")
# v1: top 5 topics picked by size
# FIG_PATH = "figures/event_topics__v1.png"
# v2: top 5 topics picked by how much they pulled the index down
# FIG_PATH = "figures/event_topics__v2.png"
# v3: same as v2, 8 events
FIG_PATH = "figures/event_topics__v3.png"
OUT_VERSION = "v2"

# (name, short name for files, window start, window end, event day)
# v1: the 3 presentation events
# EVENTS = [
#     ("COVID crash", "covid", "2020-01-21", "2020-03-20", "2020-03-16"),
#     ("SVB collapse", "svb", "2023-02-01", "2023-03-24", "2023-03-10"),
#     ("April 2025 tariffs", "tariffs", "2025-02-10", "2025-04-11", "2025-04-03"),
# ]
# v2: the 3 presentation events + 5 big VIX spikes, in date order. New windows
# follow the same shape: ~8 weeks before the event day to ~1-2 weeks after.
EVENTS = [
    ("China devaluation crash", "china2015", "2015-07-13", "2015-09-04", "2015-08-24"),
    ("December 2018 selloff", "dec2018", "2018-11-01", "2019-01-04", "2018-12-24"),
    ("COVID crash", "covid", "2020-01-21", "2020-03-20", "2020-03-16"),
    ("GameStop squeeze", "gamestop", "2020-12-07", "2021-02-05", "2021-01-27"),
    ("Russia invades Ukraine", "ukraine", "2022-01-03", "2022-03-11", "2022-02-24"),
    ("SVB collapse", "svb", "2023-02-01", "2023-03-24", "2023-03-10"),
    ("Yen carry-trade unwind", "yen2024", "2024-06-10", "2024-08-16", "2024-08-05"),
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
# v1: keep the main version (late edits kept)
# idx = idx[~idx["drop_late"] & (idx["variant"] == "core")].set_index("session_date")
# v2: daily_index__v2 has no drop_late column
idx = idx[idx["variant"] == "core"].set_index("session_date")
index_smooth = idx["index_0_100"].rolling(5).mean()

TOPICS_DIR.mkdir(parents=True, exist_ok=True)
# v1: one column per event, 3 events
# fig, axes = plt.subplots(2, 3, figsize=(16, 8), sharex="col",
#                          gridspec_kw={"height_ratios": [2, 1]})
# v2: 8 events in a 2 x 4 grid of (topics, index) pairs -> 4 rows x 4 columns
fig, axes = plt.subplots(4, 4, figsize=(22, 14), gridspec_kw={"height_ratios": [2, 1, 2, 1]})

for i, (title, slug, start, end, day) in enumerate(EVENTS):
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
    # v1: saved here, before the top 5 were picked
    # info.to_parquet(TOPICS_DIR / f"event_topics__{slug}__v1.parquet", index=False)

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

    # v2: save the pull and the top-5 rank (1 = pulled down most) with the topic table
    info["pull"] = info["topic"].map(pull)
    info["top_rank"] = info["topic"].map({t: rank for rank, t in enumerate(top, start=1)}).astype("Int64")
    info.to_parquet(TOPICS_DIR / f"event_topics__{slug}__{OUT_VERSION}.parquet", index=False)

    # weekly share of all core headlines (outliers included in the total)
    window["week"] = window["session_date"].dt.to_period("W-FRI").dt.end_time.dt.normalize()
    weekly = pd.crosstab(window["week"], window["topic"], normalize="index")

    # v2: the same weekly shares in long form for the website: one row per
    # (week, top topic), with the headline count and tone that week
    top_rows = window[window["topic"].isin(top)]
    weekly_long = (
        top_rows.groupby(["week", "topic"])["art_score"]
        .agg(n="size", mean_score="mean")
        .reindex(pd.MultiIndex.from_product([weekly.index, top], names=["week", "topic"]))
        .reset_index()
    )
    weekly_long["n"] = weekly_long["n"].fillna(0).astype(int)
    weekly_long["share"] = [weekly.loc[w, t] for w, t in zip(weekly_long["week"], weekly_long["topic"])]
    weekly_long["top_rank"] = weekly_long["topic"].map({t: rank for rank, t in enumerate(top, start=1)})
    weekly_long["keywords"] = weekly_long["topic"].map(info.set_index("topic")["keywords"])
    weekly_long = weekly_long[["week", "topic", "top_rank", "keywords", "n", "share", "mean_score"]]
    weekly_long.to_parquet(TOPICS_DIR / f"event_topics_weekly__{slug}__{OUT_VERSION}.parquet", index=False)

    print(f"\n{title}: {len(window):,} headlines, {len(info) - 1} topics, "
          f"{(window['topic'] == -1).mean():.0%} outliers")
    print(info[info["topic"].isin(top)][["topic", "keywords", "size", "mean_score", "pull"]].round(3).to_string(index=False))

    # v1: column = event
    # ax = axes[0, col]
    # v2: events 0-3 on rows 0-1, events 4-7 on rows 2-3
    row, col = 2 * (i // 4), i % 4
    ax = axes[row, col]
    for topic, color in zip(top, TOPIC_COLORS):
        label = info.loc[info["topic"] == topic, "keywords"].iloc[0]
        ax.plot(weekly.index, weekly[topic] * 100, color=color, linewidth=2, marker="o", label=label)
    ax.axvline(pd.Timestamp(day), color="black", linestyle="--", linewidth=1)
    ax.set_title(title)
    ax.legend(loc="upper left", fontsize=7)
    ax.set_xlim(pd.Timestamp(start), pd.Timestamp(end))

    # v1: ax = axes[1, col]
    ax = axes[row + 1, col]
    ax.plot(index_smooth.loc[start:end].index, index_smooth.loc[start:end], color=INDEX_COLOR, linewidth=2)
    ax.axhline(50, color="gray", linewidth=1)
    ax.axvline(pd.Timestamp(day), color="black", linestyle="--", linewidth=1)
    ax.set_ylim(0, 100)
    ax.set_xlim(pd.Timestamp(start), pd.Timestamp(end))
    ax.tick_params(axis="x", rotation=45)

# v1: labels on the first column only
# axes[0, 0].set_ylabel("Share of core headlines that week (%)")
# axes[1, 0].set_ylabel("Core index (5-session avg)")
# v2: two bands of rows
for row in (0, 2):
    axes[row, 0].set_ylabel("Share of core headlines that week (%)")
    axes[row + 1, 0].set_ylabel("Core index (5-session avg)")
fig.tight_layout()

Path(FIG_PATH).parent.mkdir(parents=True, exist_ok=True)
fig.savefig(FIG_PATH, dpi=150)
print(f"\nwrote {FIG_PATH} and {TOPICS_DIR}/event_topics__*__{OUT_VERSION}.parquet, "
      f"event_topics_weekly__*__{OUT_VERSION}.parquet")
