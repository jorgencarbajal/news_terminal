# Prompt: finish the project (steps 3–11)

Copy everything below the line into a new Claude Code session in this repo.

---

I'm finishing a daily news fear/greed index for my CS105 final project. Slides, video and report are due **Dec 7**; I present on **Dec 8**.

## Read first

- `CLAUDE.md`: how we work (I write the code myself, one line at a time) and all decisions so far
- `README.md`: the pipeline so far
- `notes/index_spec.md`: the locked index and test spec. Don't change it after seeing VIX results.
- `notes/label_results.md`: hand-label results (tag accuracy, FinBERT agreement)
- `notes/things_to_consider.md`: findings and open questions

## Where things stand

Done: backfill (Alpaca, 2015–2026, about 2.3M articles), FinBERT scores and MiniLM embeddings for all 2.11M distinct headlines, cleaning + tags (`rules_v1`, frozen), hand labels, and the index spec.

## Remaining steps, in order

3. **Download VIX** with a new `scripts/fetch_vix.py`. Nothing is written yet.
   - Source: `https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS` (no API key). Columns `observation_date, VIXCLS`, from 1990. 302 dates have a blank value. It also has a value on 2026-11-26 (Thanksgiving), so join on `session_date` and ignore non-session dates.
   - Save the exact bytes to `data/raw/fred/VIXCLS.csv` (gitignored). Skip the download if the file exists.
   - Planned order: imports (`pathlib.Path`, `requests`) → URL and output path → stop if the file exists → download → save → print a short summary.
4. **Build the index** per `notes/index_spec.md`: three variants (`all`, `no_templates`, `core`), session score = mean `p_pos - p_neg`, z against the past 126 sessions (today excluded), 0–100 = normal CDF × 100. Save as a versioned file, e.g. `data/derived/daily_index__v1.parquet`.
5. **Event-day sanity plot:** COVID (March 2020), SVB (March 2023), April 2025 tariffs. The index should drop. Do this before the VIX tests.
6. **VIX tests:** Pearson on daily changes in z vs. daily changes in VIX, lags 0–5, all three variants: 18 correlations with p-values, all reported, plus a correlation-vs-lag chart.
7. **Robustness:** Spearman rerun, rerun without extreme days, rerun without `late_edit` rows, and a note that autocorrelation makes p-values look stronger.
8. **Clustering, minimal:** BERTopic on the presentation's demo days only, using the precomputed embeddings (no re-embedding).
9. **Website or demo, minimal:** enough to pick a day and show the index plus that day's top topics. Suggest the simplest option.
10. **Update** `README.md` and `notes/project_steps.md`.
11. **Report, slides and an 8–10 minute video.** The slides must include three questions about the project that viewers can answer after watching.

## Open items in the spec to settle before step 6

- **"Extreme days"** is still undefined. Fix it (e.g., a set date range, or the top 1% of days by absolute VIX change) before seeing any results.
- **Smoothing line:** it says "No smoothing, may consider a moving average." The decision in `things_to_consider.md` is: no smoothing in the main analysis; a moving average only for the website chart or as one fixed extra variant.

## How to help

Start with step 3. For each step, lay out the file and build order first, then walk me through the code one line or small block at a time and wait for me to say "next." Given the deadline, flag anything that can be cut or kept minimal.
