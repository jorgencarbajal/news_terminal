# News Fear/Greed Index — Compute and Hardware Discussion (2026-11-13)

Summary of a planning discussion about where and how to run the pipeline in `fear_gread_layout.md` (the project plan). Covers hardware limits, run-time estimates, and issues found in the plan. All times are rough estimates, not measurements. Time a 1,000-headline test run of each step before relying on them.

---

## Background

- A TA said BERTopic is expensive and needs a GPU. Conclusion: a GPU is not required. The amount of data matters more than the hardware. A GPU mainly speeds up the embedding/FinBERT steps, and the TA's warning makes sense at around a million documents on a weak CPU.
- FinBERT and BERTopic are separate tools:
  - **FinBERT** (`ProsusAI/finbert` on Hugging Face) is a BERT-base model (~110M parameters, ~440 MB) fine-tuned on financial text. It labels each headline positive/negative/neutral. Feeds the fear/greed index.
  - **BERTopic** groups headlines into topics (embeddings -> UMAP -> HDBSCAN -> c-TF-IDF). Explains *why* the index moved.

## Data size

- Headlines since 2015, about 70–250 per day.
- About 11.9 years ≈ 4,330 days (check against the dataset's real start/end dates).
- 4,330 × 70 ≈ 303,000 (low) to 4,330 × 250 ≈ 1.08 million (high). Realistic: ~500,000–700,000.
- Embeddings: 700,000 × 384 (MiniLM vector size) × 4 bytes ≈ 1.1 GB.

## Hardware

### Kepler (home server)
- HP Compaq Elite 8300 SFF, Intel i5-3470 (4 cores, 2012, AVX but **no AVX2**), 8 GB DDR3 (max 32 GB), 256 GB SSD (~203 GB free), no GPU.
- No AVX2 means PyTorch runs slower, and some newer builds may not run at all. Check that `import torch` and a small FinBERT run work before planning around it.

### Laptop (ThinkPad X1 Carbon Gen 13)
- Intel Core Ultra (Lunar Lake), 32 GB RAM. Has AVX2/FMA, so roughly 2–3x Kepler's CPU speed. A thin laptop may slow down under long full load: plug it in and use performance mode.
- Optional: the Intel Arc integrated GPU works with PyTorch (`device="xpu"`) and could speed up FinBERT a lot, but needs extra setup.

## Run-time estimates (backfill, ~700k headlines)

FinBERT math: ~170M calculations per token × ~20 tokens per headline ≈ 3.4 billion calculations per headline. The ~20 tokens per headline is the number most likely to be off.

| Step | Kepler | Laptop | Colab T4 GPU |
|---|---|---|---|
| FinBERT sentiment | ~8–15 hrs (~20–30 headlines/s) | ~3–4 hrs (~45–75 headlines/s) | Under 1 hr |
| MiniLM embeddings (~8x lighter than FinBERT) | ~1 hr | ~30–45 min | Minutes |
| Per-day clustering (4,330 small days × ~1–2 s) | ~1–2.5 hrs | Less | n/a |

Daily live runs (~250 headlines/day) take seconds on Kepler. Kepler is fine for the live pipeline (Phase 7) and does not need a GPU.

## Backfill (Phases 3–4)

The one-time job of running every historical headline since 2015 through the pipeline: clean and dedupe, embed, score with FinBERT, then cluster each day's headlines and have the LLM label each cluster.

### Where to run it
- **A. All on Kepler:** simplest, one or two overnight runs.
- **B. Laptop computes, Kepler stores (preferred):** faster. Write results to Kepler's Postgres over Tailscale, or save parquet files and load them.
- **C. Colab GPU:** fastest, but you have to move the files and Colab sessions time out.

Kepler stays the single home for the data in all three options.

### How to run it safely
- **Make every step resumable.** Process in chunks by session date, skip articles that already have a row for that model, and log each chunk in `runs`. This matches the plan's never-overwrite rule.
- **Time a 1,000-headline test of each step first**, then multiply out.
- With 8 GB on Kepler, run one heavy step at a time and save each step's output.

## Issues found in the plan

1. **The timeline chart needs topics that match across days.** The Phase 6 stacked area chart needs consistent topics over time, but per-day clusters aren't linked until topic threads (Phase 8). For the class version, either also fit one global BERTopic model (on a sample spread across all years, then `.transform()` the rest), or show only the index line plus each day's top clusters. BERTopic's `topics_over_time` works with a global model.
2. **LLM label costs add up.** 4,330 days × ~5–8 clusters ≈ 20,000–35,000 API calls. Check the cost first. Options: batch API, label only the top 3 clusters per day, or label only presentation days first.
3. **Small days give weak clusters.** A 70-headline day may have ~40 left after filtering, and HDBSCAN may find 1–2 clusters or mark most as noise. Try HDBSCAN `min_cluster_size` ≈ 5 and UMAP `n_neighbors` ≈ 10–15 (it must be smaller than that day's headline count).
4. **Check the backfill timestamps.** The 4 pm ET close-to-close session window needs publish times. If the dataset (e.g., FNSPID) only has dates, the window can't be applied: pick a fallback rule and note it as a limitation. Also check the time zone.
5. **Kepler's RAM.** Postgres, pgvector, the website, and the job source agent share 8 GB. The cheapest fix is 32 GB (4 × 8 GB DDR3-1600 non-ECC).

## Global BERTopic model notes (if used)

- Compute embeddings once and save them (`np.save`). Pass them to `fit_transform(docs, embeddings)` so tuning UMAP/HDBSCAN doesn't re-embed.
- Fit on a sample spread across all years (50k–100k on Kepler, 200k–300k on the laptop), then `.transform()` the rest in batches.
- Use `UMAP(low_memory=True)` and keep `calculate_probabilities=False`.
- Install CPU-only PyTorch on machines without an NVIDIA GPU (saves ~2 GB of CUDA libraries).

## Disk space on Kepler

Not an issue: the project should use about 5–10 GB of the ~203 GB free.

| Item | Size |
|---|---|
| Articles table (~1M rows) | ~0.5–1 GB |
| Embeddings (1M × 384 × 4 bytes + overhead) | ~1.5–2 GB |
| pgvector HNSW index | ~1–2 GB |
| Sentiment, clusters, labels, index | Under 0.5 GB |
| Models (FinBERT + MiniLM) | ~0.5 GB |
| Python env (CPU-only PyTorch) | ~1–2 GB |

What could use a lot of space:
- The raw backfill download, if it includes full article text (could be tens of GB). Check its size, and delete it or move it off Kepler after loading headlines and summaries.
- Each extra embedding model adds ~3–4 GB (vectors + index), because of the never-overwrite rule.
- A local LLM later: ~5–20 GB per model.
- Postgres backups: keep copies off Kepler's SSD (e.g., on the laptop), so a failed SSD doesn't take both the data and the backup.

## Open questions

- Does the backfill dataset have publish times or only dates? (This decides whether the session-window design works for the backfill.)
- Run the backfill on Kepler, on the laptop, or on Colab?
- For the class timeline: add a global topic model, or simplify the chart?
- How many clusters per day get LLM labels, and what's the cost budget?
