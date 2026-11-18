# News Fear/Greed Index — Issues to Address in the Plan

## 1. The timeline chart needs topics that match across days

The Phase 6 timeline (stacked area chart showing how much each topic contributed over time) needs topics that line up from day to day. Per-day clustering gives each day its own separate clusters, and those don't get linked until topic threads in Phase 8.

**Options for the class version:**
- Also fit one global BERTopic model (on a sample spread across all years) and use its topics for the timeline, or
- Show only the index line on the timeline, plus each day's top clusters in the day view.

## 2. LLM label costs add up

4,330 days × about 5–8 clusters per day ≈ 20,000–35,000 API calls for the backfill.

**Options:**
- Check the cost per call before running everything.
- Use a batch API if the provider offers one (usually cheaper).
- Label only the top 3 clusters per day.
- Label only the days used in the presentation first, then fill in the rest later.

## 3. Small days give weak clusters

A day with 70 headlines may have about 40 left after dedupe and noise filtering. HDBSCAN may find only 1–2 clusters or mark most headlines as noise.

**Starting settings to try:**
- HDBSCAN `min_cluster_size` around 5
- UMAP `n_neighbors` around 10–15 (it must be smaller than the number of headlines that day)

Weekend and holiday news rolls into the next trading day, so Mondays will be larger.

## 4. Check the timestamps in the backfill data

The plan groups news by market session (4:00 pm ET close to the next close). If the backfill dataset (e.g., FNSPID) gives only a date and no time, this window can't be applied to the backfill.

**Check before choosing the dataset:**
- Does it have publish times, or only dates?
- What time zone are the times in?
- If only dates: decide on a fallback rule (e.g., treat all of a date's news as belonging to that day's session) and note it as a limitation.

## 5. Kepler's RAM

Postgres, pgvector, the website, and the job source agent all share 8 GB. The embeddings (about 700,000 × 384 numbers × 4 bytes ≈ 1.1 GB) fit, but there isn't much room left over.

**Cheapest fix:** upgrade to 32 GB (4 × 8 GB DDR3-1600 non-ECC).

## General: how to run the backfill safely

- **Make every step resumable.** Process in chunks by session date, skip articles that already have a row for that model, and log each chunk in `runs`. A crash halfway through then costs minutes, not hours.
- **Time a 1,000-headline test of each step first**, then multiply out to estimate the full run.
- **Where to run it:** Kepler alone (~8–15 hrs for FinBERT), laptop computing and writing to Kepler's Postgres (~3–4 hrs), or Colab GPU (under 1 hr, but you have to move the files). These times are rough estimates.
