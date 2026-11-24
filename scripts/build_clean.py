from pathlib import Path

from news_terminal.clean import CLEAN_VERSION, build_clean, dedupe, read_raw
from news_terminal.tags import TAG_VERSION, tag_articles

CLEAN_PATH = Path(f"data/derived/articles_clean__{CLEAN_VERSION}.parquet")
TAGS_PATH = Path(f"data/derived/article_tags__{TAG_VERSION}.parquet")

# if file exist throw error so there is no overwriting
if CLEAN_PATH.exists() or TAGS_PATH.exists():
    raise SystemExit("Output already exists. Bump CLEAN_VERSION or TAG_VERSION instead of overwriting.")

raw = read_raw()
clean = build_clean(dedupe(raw))
tags = tag_articles(clean)
clean.to_parquet(CLEAN_PATH, index=False)
tags.to_parquet(TAGS_PATH, index=False)

print(f"{len(raw):,} raw rows -> {len(clean):,} unique articles")
print(f"{clean['session_date'].nunique():,} sessions")
print(tags[["is_halt", "is_rating", "is_earnings", "is_template"]].mean())
print(f"wrote {CLEAN_PATH} and {TAGS_PATH}")