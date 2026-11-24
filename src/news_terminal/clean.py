import gzip
import hashlib
import json
from pathlib import Path
import pandas as pd

from news_terminal.normalize import normalize_text
from news_terminal.session import CLOSES, assign_session

RAW_DIR = Path("data/raw/alpaca/news")
# other live sources will get there own name
SOURCE = "alpaca"
CLEAN_VERSION = "clean_v1"


def read_raw() -> pd.DataFrame:
    """
    Function that reads every raw day file and returns one DataFrame with one row per article copy, duplicates included.
    """
    rows = []

    for path in sorted(RAW_DIR.glob("*/*.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            day = json.load(f)
        # each day has specific pages where the articles can be found (50 per page)
        for page in day["pages"]:
            # since fetched time is not in each article, create a new column and add it
            for article in page["news"]:
                article["collected_at"] = day["fetched_at_utc"]
                rows.append(article)

    return pd.DataFrame(rows)


def dedupe(raw: pd.DataFrame) -> pd.DataFrame:
    """
    makes sure each article appears once in the cleaned table
    """
    raw = raw.sort_values(["updated_at", "collected_at"])

    return raw.drop_duplicates("id", keep="first").reset_index(drop=True)


def build_clean(articles: pd.DataFrame) -> pd.DataFrame:
    """
    This starts the function that takes the deduped articles and returns the finished base table: the columns we keep, plus the derived ones (UTC times, hash, normalized headline, session, edit flags, version).
    """
    # this takes six columns from the articles DataFrame, renames symbols to tickers, and stores the result as a new DataFrame called clean
    clean = articles[["id", "headline", "summary", "author", "url", "symbols"]].rename(columns={"symbols": "tickers"})

    # creates the hash id to be able to match with parquet files
    clean["headline_hash"] = clean["headline"].map(lambda text: hashlib.sha1(text.encode("utf-8")).hexdigest())
    # use the imported normalize_text function to do some cleaning
    clean["headline_norm"] = clean["headline"].map(normalize_text)
    # mark the source for a later merge with other sources
    clean["source"] = SOURCE
    # created a true published at column
    clean["published_at"] = pd.to_datetime(articles["created_at"], utc=True)
    # convert strings from articles into UTC timestamps
    clean["updated_at"] = pd.to_datetime(articles["updated_at"], utc=True)
    clean["collected_at"] = pd.to_datetime(articles["collected_at"], utc=True)
    # use the imported session function to find what session data the published article belongs to
    clean["session_date"] = assign_session(clean["published_at"])
    # gap in seconds between updated and published times
    clean["edit_gap_s"] = (clean["updated_at"] - clean["published_at"]).dt.total_seconds()
    # stores those close times,
    session_close = CLOSES.loc[clean["session_date"]].array
    # if edited after the close mark as true
    clean["late_edit"] = clean["updated_at"] > session_close
    # mark incomplete sessions
    clean["session_complete"] = (clean["session_date"] > "2015-01-02") & (clean["session_date"] < clean["session_date"].max())
    # Later if we change a rule, say how late_edit is defined or how sessions are assigned. Idea would be to compare multiple and rerun results
    clean["clean_version"] = CLEAN_VERSION

    return clean