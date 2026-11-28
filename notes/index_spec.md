# Index Spec

Every decision about the index and the VIX tests. Don't change any of it after seeing VIX results. If something must change, write down what and why.

Ideas and the processes are locked before anything is actually ran. This md is that documentation.

## Inputs

- Articles: `articles_clean__clean_v1.parquet`, complete sessions only there are only a few incomplete sessions at the beginning and end of the dataset.
- Tags: `article_tags__rules_v1.parquet` (frozen)
- Scores: `finbert_scores__ProsusAI-finbert__fp32.parquet`, joined on `headline_hash`

## Index

1. **Article score:** `p_pos - p_neg` (from -1 to +1)
2. **Session score:** mean article score per `session_date` (from -1 to +1)
3. **Z-score:** (session score − mean of the past 126 sessions) / std of the past 126 sessions. Past sessions only, today excluded. The first 126 sessions get no value.
4. **0–100:** normal CDF of z × 100 (z = 0 → 50). For display only; tests use z. (the displayed index score)
5. **No smoothing** in the index or the tests. A 5-session trailing average is used only for charts (decided 2026-11-27).

## Variants

- `all`: every article
- `no_templates`: drops `is_template`
- `core`: drops `is_template`, `is_halt`, `is_rating`, `is_earnings`

## VIX

- Daily VIX close (FRED `VIXCLS`), align with `session_date` in the cleaned dataset.
- Sessions missing a VIX value are skipped

## Tests

1. **Same day:** Pearson between the daily change in z and the daily change in VIX. Expected sign: negative.
2. **Lags 1–5:** z change on day *t* vs. VIX change on day *t + k* (checks whether today's news lines up with VIX moves 1–5 days later)
3. **Report all of them:** 3 variants × 6 lags = 18 correlations. Don't pick the best one. (compare all the variants and the 0-5 day lags)

## Robustness

- Spearman rerun
- Rerun without extreme days. **Decided 2026-11-28, before any VIX results:** drop the top 1% of sessions by absolute daily VIX change (computed on the sessions used in the test, after skipping missing VIX). Prediction written down beforehand: the correlation will mostly come from extreme days and be weak or gone on normal days.
- Rerun without `late_edit` rows
- Note in the write-up: daily series are autocorrelated, so p-values look stronger than they are

## Sanity check (before the tests)

- Plot the index around COVID (March 2020), SVB (March 2023) and the April 2025 tariffs. It should drop.
