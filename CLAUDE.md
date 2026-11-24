# CLAUDE.md

A daily news fear/greed index (0–100) built from financial headlines. See `README.md` for the overview.

## How we work

- **I write the code myself, line by line.** Don't write or edit source files unless I ask. For each task:
  1. Lay out the folder/file structure and the order we'll build it in.
  2. Go one line (or small block) at a time: show the code, explain what it's for, and how it connects to the rest.
  3. Explain syntax the way `notes/syntax_prompt.md` describes: a short plain-English summary first, then left to right (variables/objects and their types, function vs. method calls, arguments, what each step returns, whether anything is modified in place, how the result is used).
- Editing notes and markdown files is fine when I ask.
- Work one topic at a time. Done: **backfill → scoring/embeddings → cleaning + tags + checks**. Next: **hand-label sample (tag accuracy) → index → VIX analysis → clustering → website**.

## Where the plan lives

- `notes/fear_gread_layout.md`: full project plan (components, database, risks)
- `notes/project_steps.md`: phases and checklists
- `notes/things_to_consider.md`: open questions and findings. Add new ones here as bullets.

## Decisions so far

- **Backfill source:** Alpaca news API (`/v1beta1/news`), the full Benzinga feed, from 2015-01-01. Keys in `.env` as `ALPACA_API_KEY` / `ALPACA_API_SECRET`. Limit 200 requests/min, 50 articles per page, paginated with `page_token`.
- **Alpaca filters and sorts by `updated_at`, not `created_at`.** Raw files are grouped by UTC day of `updated_at`. Cleaning regroups by `created_at`, converted to a market session.
- **Backfill is download only:** full API responses saved as `data/raw/alpaca/news/YYYY/YYYY-MM-DD.json.gz`, one UTC day per file, through yesterday. A day counts as done when its file exists (write to `.tmp`, then rename).
- **A "day" is a market session:** previous trading day's real NYSE close to this day's real close, including early closes like 1:00 pm. Weekend and holiday news rolls into the next session.
- **Cleaning tags rows and never drops them.** Filtering happens later, at query time.
- **Cleaning is built** (`src/news_terminal/`: `session.py`, `normalize.py`, `tags.py`, `clean.py`; run with `scripts/build_clean.py`, checked by `scripts/check_clean.py`). Outputs in `data/derived/`:
  - `articles_clean__clean_v1.parquet`: one row per `id` (earliest version kept), with `headline`, `headline_hash`, `headline_norm`, `summary`, `author`, `url`, `tickers`, `source`, `published_at`/`updated_at`/`collected_at` (UTC), `session_date`, `edit_gap_s`, `late_edit`, `session_complete`, `clean_version`.
  - `article_tags__rules_v1.parquet`: `id`, `is_halt`, `is_rating`, `is_earnings`, `is_template`, `tag_version`. Join on `id`. New rules → new file (`rules_v2`), the clean table isn't rebuilt.
  - Shares: halt 1.2%, rating 21.9%, earnings 16.3%, template 12.9%. Market-wide halts are deliberately *not* `is_halt`. No macro tag yet.
- **Index uses the average sentiment per article per session** (not counts; volume doubles over time), then a rolling z-score. Templates should be filtered out (their share swings 2%→25%→9% by year). Pick filters/weights before looking at VIX; report fixed variants.
- **Storage:** Parquet first; Postgres + pgvector on kepler later.
- **Live pipeline is deferred.** The website will show only the downloaded backfill data.

## Data rules

- Store headline, summary, source, url, tickers, `published_at` and `collected_at` (both UTC, separate columns), and a text hash. Never full paywalled text.
- Never refetch data that's already cached on disk.
- Derived data is never overwritten. Tag outputs with the version/params that produced them.
- Each source is its own adapter returning the same standard record.
- `data/raw/` stays out of git (licensed content).

## Environment

- Windows, Python 3.12, managed with uv. Run things from the repo root with `uv run`.
- Package code lives in `src/news_terminal/`; one-off scripts are in `scripts/`; tests go in `test/` (run `uv run pytest`), notebooks in `notebooks/`.
- The Windows console shows `�` for characters it can't display. Check suspected encoding problems in Python (look at the code points), not from terminal output.
