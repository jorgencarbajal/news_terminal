# Project Steps

Every step of the News Fear/Greed Index, in order. Steps without a label are part of the class project. Steps labeled **(Future implementation)** come after the class.

See `fear-greed-index-plan.md` for the full plan and `things_to_consider.md` for open questions.

---

## Phase 1 — Setup

- [ ] Set up Postgres + pgvector on kepler
- [ ] Update the project layout and `pyproject.toml` (project name, description, dependencies)
- [ ] Confirm the Python version works with torch, sentence-transformers, BERTopic, umap-learn, and hdbscan
- [ ] Create the database schema (`sources`, `articles`, `embeddings`, `sentiment`, `clusters`, `cluster_members`, `cluster_labels`, `daily_index`, `market_data`, `runs`)
- [ ] Write `llm.py`: one module for all LLM calls, with the provider and model set in config
- [ ] Set up the LLM API account and key (stored outside the repo)
- [ ] Update the README to reflect the new direction (Postgres on kepler, website on the domain)

## Phase 2 — Historical data (backfill)

- [x] Compare backfill options (FNSPID, GDELT, paid news APIs) on date range, coverage, cost, and terms
- [x] Choose a dataset and a date range: Alpaca (Benzinga), 2015-01-01 to 2026-11-11
- [x] Define the standard article record (headline, summary, source, url, published_at, collected_at, text_hash)
- [x] Build the source adapter pattern (each source returns the standard record)
- [x] Write the backfill adapter and load the dataset (Parquet for now; `articles` table in Postgres later)
- [x] Check the load: article counts per session, gaps, timestamp time zones (`scripts/check_clean.py`)

## Phase 3 — Cleaning and scoring

- [x] Normalize text (HTML entities, Unicode NFKC, whitespace, lowercase) into `headline_norm`; exact `headline` kept for the hash
- [x] Dedupe by Alpaca `id`, keeping the earliest version (only 2 duplicate ids); exact-duplicate headlines share a `headline_hash`
- [x] Assign each article to a market session (real NYSE closes incl. early closes, via `exchange_calendars`; weekends and holidays roll into the next trading day)
- [x] Tag (not drop) halts, ratings, earnings, templates (`tags.py`, `rules_v1`); edit columns `edit_gap_s`, `late_edit`; `session_complete`
- [ ] Macro tag (watch the nasdaq/dow/bank pitfalls)
- [ ] Hand-label ~200 articles (category per row, stratified by year and tag) and measure each tag's precision/recall
- [x] Generate embeddings (MiniLM, `.npy` keyed by `headline_hash`; pgvector later)
- [ ] (Optional) Mark near-duplicates (syndicated stories) by embedding similarity, keeping a count of outlets
- [x] Score every distinct headline with FinBERT (p_pos, p_neg, p_neu; score = p_pos - p_neg)

## Phase 4 — Clustering and summaries

- [ ] Cluster each session's articles with UMAP + HDBSCAN
- [ ] Tune clustering settings on a few sample days (cluster size, share of articles marked as noise)
- [ ] Store clusters, members, and centroids
- [ ] Compute per-cluster stats: size, mean sentiment, share of the day's fear and greed
- [ ] Write the LLM prompt for cluster labels and summaries (use only the given headlines, no hindsight)
- [ ] Validate LLM output with pydantic (retry once, then mark failed)
- [ ] Generate labels and summaries for every cluster in the backfill

## Phase 5 — Index and analysis

- [ ] Compute the raw daily score (mean article sentiment per session)
- [ ] Normalize with a rolling z-score using only past days, then scale to 0–100
- [ ] Store the index with an `index_version`
- [ ] Load market data: VIX, SPY, high-yield spread (FRED `BAMLH0A0HYM2`)
- [ ] Same-day Pearson: daily change in the index vs. daily change in VIX
- [ ] Lagged Pearson: news shifted 1–5 days earlier (and later as a check); plot correlation vs. lag
- [ ] Robustness: Spearman rerun, rerun without extreme days, note on autocorrelation
- [ ] Event check: index around known shock days (March 2020, SVB March 2023, tariff announcements)
- [ ] Hand-label ~200 headlines and measure FinBERT's agreement
- [ ] Cluster check: do known events appear as their own topic; topic coherence score
- [ ] Write up results with a plain-English conclusion ("leading indicator," not "cause")

## Phase 6 — Website v1

- [ ] Choose the frontend framework
- [ ] Build a FastAPI backend serving the index, clusters, and summaries as JSON
- [ ] Day picker page: fear/greed gauge, cluster cards (label, summary, sentiment bar, top headlines)
- [ ] 2D map of the day's articles, colored by cluster
- [ ] Timeline: index over time as a stacked area chart by topic
- [ ] Deploy to markets.jorgecarbajal.dev

## Phase 7 — Class wrap-up

- [ ] Write the final report
- [ ] Build the presentation
- [ ] Rehearse a live demo of the website (with a fallback recording)

---

## Phase 8 — Live pipeline (Future implementation)

- [ ] Write live source adapters: RSS feeds (WSJ, FT, CNBC, MarketWatch, Yahoo Finance), Finnhub, Reddit
- [ ] Schedule collectors and pipeline steps with systemd timers on kepler
- [ ] Run backfill and live sources side by side for an overlap period; check for a jump in the index
- [ ] Consider per-source normalization if the source mix shifts the index
- [ ] Add monitoring: alert when a collector fails or a day has too few articles

## Phase 9 — Topic threads (Future implementation)

- [ ] Link clusters across days by centroid similarity (or BERTopic `topics_over_time`)
- [ ] Handle stories that split or merge
- [ ] Thread view on the website: watch a story appear, grow, peak, and fade

## Phase 10 — Narrative novelty and relevance (Future implementation)

- [ ] Compute novelty: distance of each cluster from anything in the last ~30 days
- [ ] Decide the distance metric and lookback window
- [ ] Define a relevance measure (coverage x novelty, decay by topic age)
- [ ] Bubble chart on the website: topics sized by relevance

## Phase 11 — Fed summarizer integration (Future implementation)

- [ ] Fed collectors: FOMC statements, minutes, speeches (see `fed-macro-summarizer-plan.md`)
- [ ] Hawkish/dovish scoring with a Fed-specific classifier (e.g., FOMC-RoBERTa), averaged per document
- [ ] LLM summaries of Fed documents
- [ ] Add economic releases (CPI, jobs, GDP, PCE), then interview transcripts

## Phase 12 — Local LLM and evaluations (Future implementation)

- [ ] Decide on hardware for kepler (GPU or not)
- [ ] Serve an open-weight model with Ollama or llama.cpp
- [ ] Switch `llm.py` to the local model through config
- [ ] Compare API vs. local models on summary quality, valid-JSON rate, speed, and consistency
- [ ] Granger causality (with ADF stationarity check) for a stronger "leads" claim

## Phase 13 — SPY model features (Future implementation)

- [ ] Hybrid index: combine the text index with market indicators (VIX, credit spreads, put/call)
- [ ] Export features to the SPY model: daily index, topic fear shares, novelty, Fed stance
- [ ] Backtest only on data published after each model's training cutoff (avoid leakage)

## Phase 14 — Macro regimes (Future implementation, parked)

- [ ] Cluster macro indicators into regimes (e.g., tightening + inflation, easing + recession)
- [ ] Check whether news fear means something different in each regime
- [ ] Explore downturn prediction
