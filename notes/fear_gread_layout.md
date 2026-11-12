# News Fear/Greed Index — Project Plan

A pipeline that collects financial news from many sources, groups each day's articles into topics, scores the sentiment of every article, and combines it all into a daily fear/greed score (0–100) that can be broken down by topic. It runs on kepler, stores everything in Postgres, and shows up on markets.jorgecarbajal.dev.

This is both the final project for the data analysis class and the base for a feature in the future SPY model. Everything is built for the long run; the class deliverable is a milestone along the way, not a separate throwaway version.

---

## Goal

- Answer a real research question with text data: **does a text-based fear/greed index track or lead market fear?**
- Build a daily topic view: on any given day, what was the news about, how scared or greedy was it, and which topics drove the score.
- Produce clean, timestamped, versioned data (daily index, topics, novelty) that can later become features in the SPY model.

## What it shows on a resume

- An end-to-end text data pipeline (collection, cleaning, embeddings, clustering, sentiment, aggregation)
- Topic modeling on real news (BERTopic-style embeddings + clustering)
- A hypothesis test with time series data (Pearson correlation, same-day and lagged)
- An LLM layer for labels and summaries, with schema-validated output
- A public-facing website that serves the results

---

## Research question

**Does a fear/greed index built only from news text track or lead market-based fear?**

- **H0:** Changes in the text index have no relationship with changes in market fear.
- **H1:** Changes in the text index are correlated with, or come before, changes in market fear.

Market fear measures to compare against (all free):
- VIX (daily close)
- High-yield credit spread (FRED: `BAMLH0A0HYM2`)
- SPY daily returns (same day and next day)

Main test: **Pearson correlation** (covered in class).

1. **Same-day Pearson:** daily change in the index vs. daily change in VIX. Answers "do they move together?"
2. **Lagged Pearson:** repeat with the news index shifted 1–5 days earlier (and later, as a check). If the correlation holds when news comes first, news leads. Plot correlation vs. lag in days.
3. **Robustness:**
   - Use daily *changes*, not levels (two series that both trend can correlate by accident).
   - Rerun with Spearman and with extreme days (e.g., March 2020) removed, to show a few outliers aren't driving the result.
   - Note in the write-up that daily time series are autocorrelated, which can make p-values look stronger than they are.
4. **Event check:** look at the index around known shock days (e.g., March 2020, SVB in March 2023, tariff announcements) and confirm it moved.

Wording: the result can show news is a **leading indicator** of VIX, not that it **causes** VIX moves.

Optional / next steps: Granger causality (statsmodels, both directions, after an ADF stationarity check) for a stronger "leads" claim; a chi-squared test on a fear/neutral/greed × VIX up/down table as a simple presentation extra.

The index is **text-only** for this project. Combining it with market indicators is a later step (see `things_to_consider.md`).

---

## How it works

```
source adapters (backfill dataset + live feeds)
   -> raw articles into Postgres (published_at, collected_at, text hash)
   -> clean + dedupe + noise filter
   -> embeddings (sentence-transformers)      -> stored with pgvector
   -> sentiment per article (FinBERT)
   -> clustering per day (UMAP + HDBSCAN)
   -> per-cluster stats (size, sentiment, share of fear)
   -> LLM writes a label + summary per cluster
   -> daily fear/greed index (0-100) + topic breakdown
   -> analysis notebooks (hypothesis test)
   -> API -> website
```

### Who does what

| Job | Tool | Runs on | Unit |
|---|---|---|---|
| Embeddings | sentence-transformers (small model) | CPU is fine | per article |
| Clustering | UMAP + HDBSCAN (BERTopic pieces) | CPU | per day |
| Sentiment | FinBERT (small classifier, not an LLM) | CPU is fine | per article |
| Labels + summaries | LLM through the API (local model later) | API | per cluster per day |

No model is trained in this project. All models are used as-is.

---

## Components

### 1. Source adapters

Every source is its own small module that returns the same standard article record. Adding or replacing a source never touches the rest of the pipeline.

**Backfill (historical):** a paid or free historical dataset with years of dated headlines. Candidates to evaluate:
- FNSPID (free, financial news headlines, many years)
- GDELT (free, very large, global news)
- Paid news APIs with history (e.g., Tiingo, Benzinga, Polygon); compare coverage, date range, cost, and terms

**Live (ongoing):** free, possibly delayed sources:
- RSS feeds with headlines + summaries (WSJ, FT, CNBC, MarketWatch, Yahoo Finance, etc.)
- Finnhub free news tier
- Reddit (r/investing, r/wallstreetbets) for retail sentiment
- Fed communications (from `fed-macro-summarizer-plan.md`)

Rules:
- Store headline, summary/snippet, source, URL, `published_at`, and `collected_at`. Both times in UTC, as separate columns.
- Store a hash of the text so the same article is never processed twice.
- Store headlines and summaries only, never full paywalled text. Link out to the original.

### 2. Cleaning and filtering

- Normalize text (whitespace, HTML, encoding).
- Exact duplicates: drop by hash.
- Near duplicates (the same wire story syndicated across outlets): drop by embedding similarity, but keep a count, since "how many outlets ran this" is useful for coverage.
- Noise filter: drop earnings/company-specific noise. The existing `rules.py` keyword rules are a starting point.

### 3. Embeddings

- A small sentence-transformer model (e.g., `all-MiniLM-L6-v2` or `bge-small`) turns each article into a vector.
- Store vectors in Postgres with pgvector, tagged with the embedding model name.

### 4. Sentiment

- FinBERT scores each article on its own (not compared to its cluster). It outputs probabilities for positive, negative, and neutral.
- Article score = P(positive) - P(negative), from -1 to +1.
- Why FinBERT and not an LLM for this: an LLM has read about how past events turned out, so it can score old headlines with hindsight, which would make the backfill look more predictive than it really is. FinBERT only reacts to the tone of the words.

### 5. Clustering (topics of the day)

- For each day, cluster that day's article embeddings with UMAP + HDBSCAN.
- HDBSCAN marks some articles as noise (no cluster). That is expected; store them anyway.
- Store each cluster's centroid so clusters can later be linked across days (topic threads) and compared to past days (novelty).

### 6. Daily fear/greed index

1. Raw daily score = mean article sentiment for the day (weights by source or coverage can be added later).
2. Normalize with a rolling z-score using **only past data** (e.g., the previous 252 trading days), so the index never uses information from the future.
3. Map the z-score to 0–100 (normal CDF x 100). 0 = extreme fear, 100 = extreme greed.
4. Topic breakdown: each cluster's share of the day's negative (fear) and positive (greed) sentiment, e.g., "62% of today's fear came from the tariff cluster."

Every index row is tagged with an `index_version`, so the formula can change without overwriting old results.

**Defining a "day":** news should be grouped by market sessions, not calendar days. Use the window from one market close (4:00 pm ET) to the next. Weekend and holiday news rolls into the next trading day. This keeps the comparison against VIX and SPY honest.

### 7. LLM labels and summaries

- For each cluster, the LLM reads the cluster's top headlines and returns JSON:

```json
{
  "label": "Regional bank stress",
  "summary": "Two to four sentences in plain English.",
  "key_entities": ["SVB", "FDIC", "regional banks"]
}
```

- Validate with pydantic. If invalid, retry once, then mark it failed.
- The prompt tells the model to use only the headlines it is given (no hindsight).
- All LLM calls go through one module (`llm.py`). The rest of the code never calls a provider directly, so switching from the API to a local model on kepler is a settings change, and comparing models is a loop.
- Save the model name, prompt version, and raw response with every result.

### 8. Analysis

- Jupyter notebooks that read from Postgres and run the hypothesis tests.
- Market data (VIX, credit spread, SPY) is pulled into its own table so the notebooks and the website use the same numbers.

### 9. Website

- **Day picker**: choose a date and see:
  - the fear/greed gauge for that day
  - cluster cards: LLM label, summary, sentiment bar, top headlines from each source
  - a 2D map of that day's articles, colored by cluster
- **Timeline**: fear/greed over time as a stacked area chart, showing how much each topic contributed
- **Topic threads** (long run): click a cluster and follow it across days
- **Bubble chart** (long run): topics sized by coverage or relevance (see `things_to_consider.md`)

---

## Database (Postgres + pgvector on kepler)

| Table | What it holds |
|---|---|
| `sources` | id, name, type (backfill/live), url, terms_notes |
| `articles` | id, source_id, headline, summary, url, published_at, collected_at, text_hash, is_noise, duplicate_of |
| `embeddings` | article_id, model, vector |
| `sentiment` | article_id, model, p_pos, p_neg, p_neu, score |
| `clusters` | id, session_date, run_id, size, mean_sentiment, fear_share, greed_share, centroid |
| `cluster_members` | cluster_id, article_id, probability |
| `cluster_labels` | cluster_id, model, prompt_version, label, summary, raw_json |
| `daily_index` | session_date, index_version, raw_score, z_score, index_0_100, article_count |
| `market_data` | date, symbol, close (VIX, SPY, HY spread) |
| `runs` | id, step, model/params, started_at, finished_at, notes |

Design rule: **derived data is never overwritten.** Every derived row records which model, parameters, and version produced it. Re-running with a new embedding model, clustering setting, or index formula adds new rows beside the old ones, so results stay comparable and reproducible.

---

## Tech stack

- Python (uv for dependencies)
- Postgres + pgvector
- sentence-transformers, BERTopic / umap-learn / hdbscan, transformers (FinBERT)
- pandas, scipy (Pearson/Spearman), statsmodels (optional Granger), Jupyter
- LLM API (behind `llm.py`); Ollama or llama.cpp later
- Scheduling: systemd timers on kepler
- Website: FastAPI serving JSON + a frontend (framework still to decide)

This replaces the earlier README direction (SQLite + Streamlit on a Raspberry Pi). The Pi can't run the embedding and clustering steps comfortably, and the site now goes on the domain.

---

## Phases

Phases 1–6 make up the class deliverable. Every phase builds the real system; nothing is a throwaway prototype.

| Phase | Deliverable | Class |
|---|---|---|
| 1 | Postgres + pgvector on kepler; schema; project layout; `llm.py` wrapper | yes |
| 2 | Backfill source chosen and loaded; source adapter pattern in place | yes |
| 3 | Cleaning, dedupe, embeddings, and FinBERT sentiment over the backfill | yes |
| 4 | Daily clustering + LLM labels and summaries | yes |
| 5 | Daily index + market data + hypothesis-test notebooks; results written up | yes |
| 6 | Website v1: day picker, gauge, cluster cards, timeline | yes |
| 7 | Live pipeline: RSS/Finnhub/Reddit/Fed adapters on systemd timers | |
| 8 | Topic threads: link clusters across days; thread view on the site | |
| 9 | Narrative novelty + bubble chart relevance | |
| 10 | Evaluations: hand-labeled sentiment set, cluster quality, API vs. local LLM | |
| 11 | Hybrid index (text + market) and export of features to the SPY model | |

If time is short before the presentation, phase 6 can be a minimal version of the site. Phases 1–5 hold the analysis and are the priority.

---

## Evaluation

- **Hypothesis**: the tests in the research question section, with plots and a plain-English conclusion either way.
- **Sentiment check**: hand-label ~200 headlines (fear / neutral / greed) and measure FinBERT's agreement.
- **Cluster check**: spot-check known event days to see whether the event shows up as its own cluster; report the share of articles marked as noise and a topic coherence score.

---

## Notes and risks

- **Timestamps matter.** Publish times must be accurate, and the session window (close to close) must be applied the same way everywhere, or the analysis uses information before it existed.
- **No lookahead in normalization.** Rolling statistics use only past days.
- **Source mix changes.** The backfill dataset and the live feeds are different sources, so the index can jump when switching from one to the other. Plan an overlap period and consider normalizing per source.
- **Headlines only.** Headlines and short summaries carry less information than full articles. Note this as a limitation.
- **FinBERT's domain.** It was trained on older financial text and may misread newer slang (especially Reddit). The hand-labeled check measures this.
- **Source terms.** Check each source's terms before storing anything beyond headlines and summaries.
- **Data cost.** Timely, complete news data is expensive. Describe in the project write-up how the free/delayed live sources limit it.

---

## Open decisions

- Which backfill dataset (coverage vs. cost vs. terms)
- Which embedding model
- Frontend framework for the site
- Whether kepler gets a GPU (only matters for a local LLM later)
