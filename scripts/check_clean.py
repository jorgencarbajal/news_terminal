"""Sanity checks on the cleaned articles and tags before building the index.

Read-only: loads the clean table, the tags, and the score/embedding hash lists,
then prints each check's result. Nothing is written.

Run from the repo root:
    uv run python scripts/check_clean.py
"""

import pandas as pd

from news_terminal.session import CLOSES

CLEAN_PATH = "data/derived/articles_clean__clean_v1.parquet"
TAGS_PATH = "data/derived/article_tags__rules_v1.parquet"
SCORES_PATH = "data/derived/finbert_scores__ProsusAI-finbert__fp32.parquet"
EMBED_HASHES_PATH = "data/derived/embeddings__all-MiniLM-L6-v2__hashes.parquet"
TAG_COLUMNS = ["is_halt", "is_rating", "is_earnings", "is_template"]


def check_ids(clean: pd.DataFrame) -> None:
    """
    - every article id appears exactly once
    """
    dupes = clean["id"].duplicated().sum()
    print(f"[ids] {len(clean):,} rows, {dupes:,} duplicate ids")


def check_joins(clean: pd.DataFrame) -> None:
    """
    - every headline_hash has a FinBERT score and an embedding (otherwise it silently drops out of the index)
    """
    scores = pd.read_parquet(SCORES_PATH, columns=["headline_hash"])["headline_hash"]
    embeds = pd.read_parquet(EMBED_HASHES_PATH, columns=["headline_hash"])["headline_hash"]
    no_score = (~clean["headline_hash"].isin(scores)).sum()
    no_embed = (~clean["headline_hash"].isin(embeds)).sum()
    print(f"[joins] {no_score:,} articles missing a score, {no_embed:,} missing an embedding")


def check_sessions(clean: pd.DataFrame) -> None:
    """
    - every trading session in the data window has articles
    - flag sessions with far fewer articles than nearby sessions (possible download gaps)
    """
    complete = clean[clean["session_complete"]]
    counts = complete.groupby("session_date").size()

    expected = CLOSES.loc[counts.index.min():counts.index.max()].index
    missing = expected.difference(counts.index)
    print(f"[sessions] {len(counts):,} complete sessions, {len(missing):,} trading sessions with no articles")

    nearby = counts.rolling(21, center=True, min_periods=5).median()
    low = counts[counts < 0.25 * nearby]
    print(f"[sessions] {len(low):,} sessions under 25% of their 21-session median:")
    print(low.to_string() if len(low) else "  none")

    print("[sessions] articles per session, by year (median / min / max):")
    by_year = counts.groupby(counts.index.year).agg(["median", "min", "max"])
    print(by_year.to_string())


def check_tags_by_year(clean: pd.DataFrame, tags: pd.DataFrame) -> None:
    """
    - share of each tag per year; a sudden drop or jump means a rule stopped matching a format
    """
    merged = tags.merge(clean[["id", "session_date"]], on="id")
    shares = merged.groupby(merged["session_date"].dt.year)[TAG_COLUMNS].mean().round(3)
    print("[tags] share of articles per year:")
    print(shares.to_string())


def spot_checks(clean: pd.DataFrame) -> None:
    """
    - print real rows around an early close and a DST change to eyeball the session boundaries
    """
    columns = ["published_at", "session_date", "headline"]
    windows = {
        "early close 2025-11-28 (1 pm ET = 18:00 UTC)": ("2025-11-28 17:50", "2025-11-28 18:10"),
        "DST 2025-03-10 (4 pm ET = 20:00 UTC)": ("2025-03-10 19:50", "2025-03-10 20:10"),
        "standard time 2025-03-07 (4 pm ET = 21:00 UTC)": ("2025-03-07 20:50", "2025-03-07 21:10"),
    }
    for label, (start, end) in windows.items():
        in_window = clean["published_at"].between(pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC"))
        rows = clean.loc[in_window, columns].sort_values("published_at")
        print(f"[spot] {label}:")
        print(rows.head(12).to_string(index=False, max_colwidth=70))


clean = pd.read_parquet(CLEAN_PATH, columns=["id", "headline", "headline_hash", "published_at", "session_date", "session_complete"])
tags = pd.read_parquet(TAGS_PATH)

check_ids(clean)
check_joins(clean)
check_sessions(clean)
check_tags_by_year(clean, tags)
spot_checks(clean)
