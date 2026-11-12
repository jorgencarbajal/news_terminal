# Prompt for a new Claude Code session: data aggregation + cleaning

Copy everything below the line into the new session.

---

I'm building a daily news fear/greed index in this repo. This session is about **data aggregation and cleaning**: getting historical headlines into a clean, deduplicated, session-tagged dataset that the later steps (embeddings, FinBERT sentiment, daily clustering) can run on. Don't build the embedding, sentiment, or clustering steps yet.

## Read these first

- `README.md`: short project overview
- `notes/fear_gread_layout.md`: the full plan. Most relevant: "Components" sections 1 (Source adapters) and 2 (Cleaning and filtering), "Database", and "Notes and risks"
- `notes/project_steps.md`: Phase 2 (Historical data) and Phase 3 (Cleaning and scoring) are what this session covers
- `notes/things_to_consider.md`: open questions
- `news_terminal/scripts/check_news_coverage.py`: a coverage-check script that already has working fetch/parse functions for Alpaca and Benzinga, a standard `Article` record, session-window logic, and raw-JSON caching. Reuse it as the starting point for source adapters.
- `news_terminal/src/news_terminal/rules.py`: keyword rules used as the noise filter

## What we already learned about data sources

- **Alpaca news API is the leading backfill source.** Checked across 10 test sessions (2019–2025): 450–1,300 articles and 66–239 macro headlines per session, which is enough for daily clustering. History starts 2015-01-01. Every article's source is Benzinga, so it's effectively the full Benzinga feed. Only ~19% of articles have a summary, so the pipeline must work from headlines alone. No channels, only tickers. Keys in `.env` as `ALPACA_API_KEY` / `ALPACA_API_SECRET`. Paginates with `page_token`, 50 per page.
- **Benzinga direct (my key) is not usable.** The plan is restricted: 0–76 articles per session, all ticker-tagged, page size capped at 25, Economics channel returns nothing. Auth only works with the `token` query param. Its `-0400` timestamp offset is real year-round.
- **Shock days show up as a higher macro share** (26–28% vs. 12–18% on quiet days), not as higher total volume.
- **Still to check:** Alpaca's data terms for storing articles and displaying them on a public website.
- Raw coverage-check pulls are cached in `data/raw/coverage_check/` (gitignored). `samples.csv` there has 579 labeled headlines for hand-checking.

## Rules and decisions already made

- Store headline, summary, source, url, tickers, `published_at` and `collected_at` (both UTC, separate columns), and a text hash. Never full paywalled text.
- A "day" is a market session: 4:00 pm ET previous trading day to 4:00 pm ET (zoneinfo `America/New_York`, NYSE holiday calendar). Weekend/holiday news rolls into the next session.
- Cache raw API responses on disk and never refetch what's cached.
- Derived data is never overwritten: tag outputs with the version/params that produced them.
- Each source is its own adapter returning the same standard record.
- Target storage is Postgres + pgvector on kepler (not set up yet). Python 3.12, managed with uv.
- Raw data under `data/raw/` stays out of git.

## Known label/cleaning issues to handle

- Bare `nasdaq` / `dow` matched exchange tags ("NASDAQ: PFE") and Dow Inc.; the coverage script now only counts index phrases
- "No tickers" catches politics and entertainment stories
- "bank" catches analyst ratings on individual banks
- Syndicated / near-duplicate stories need dedupe (keep a count of copies)
- Text has HTML entities and odd encoding (e.g., "Refer�ncia")

## What I want to work through

1. The backfill plan: date range, how to pull years of Alpaca news efficiently (rate limits, resumable progress, raw storage layout and size)
2. The cleaning pipeline: text normalization, exact and near-duplicate removal, session assignment, noise filtering, and whether to filter for macro at this stage or keep everything and filter later
3. Storage: Parquet files first or straight into Postgres, and the table design for raw vs. cleaned articles
4. How to check the cleaned data is right (counts per session, gaps, duplicates, spot checks)

Start by reading the files above, then propose a plan for these four before writing code.
