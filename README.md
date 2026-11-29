# News Terminal

## Goal

The goal is to build a live news pipeline. Everyday we pull alpaca/benzinga news headlines, score and cluster. From the scoring we build a fear/greed index. This index would hopefully serve as a feature in a larger model later down the road. The clustering is for attempting to get a surface level understanding of what the index means. In the end we hope to build an index that can lead/lag spikes in volatility events (VIX).

The models used were finBERT and BERTopic. Papers links below.  
finBERT (sentiment score): https://huggingface.co/papers/1908.10063
BERTopic (clustering): https://arxiv.org/abs/2203.05794
MiniLM (embedding): https://arxiv.org/abs/2002.10957 & https://arxiv.org/abs/1908.10084

## Structure

We use `uv` to manage the project.

**data:** raw stays out of git

**notes:** is a folder of context for LLM's. Lots of thought and ideas are scattered through there and may conflict with eachother. Will be removed once the project is complete.

**scripts:** is a folder of nothing but standalone scripts.

**src:** is where all the magic lives.

**test:** is a directory for testing different sections of the project.

## Pipeline (how to run)

`uv sync` to sync the dependancies

1. `uv run python -m news_terminal.backfill` runs the backfill file. It lives inside the news_terminal dir and uses API keys from `.env`. Havent had a chance to fully read the file but the longterm plan is to have more than just an Alpaca source. `data/raw/alpaca/news` will end up with all the json.gz files for each day. We will also need to fetch the VIX data which can be done with `uv run python scripts/fetch_vix.py`.

2. `uv run python scripts/build_headlines.py` runs the script that reads every raw day file and gives each distinct headline a SHA-1 hash of its exact text. It saves the result to `data/derived/headlines/headlines_sha1_exact.parquet` (headline_hash, headline).

3. Upload `data/derived/headlines/headlines_sha1_exact.parquet` to Google Drive. We used Google Colab to rent some compute and ran `scripts/colab_full_run.ipynb` (a 32hr job became 36min). It scores every headline with FinBERT (p_pos, p_neg, p_neu) and saves the scores (`finbert_scores__ProsusAI-finbert__fp32.parquet`). Next it embeds every headline with MiniLM (384 numbers each), and saves the .npy (`embeddings__all-MiniLM-L6-v2.npy`). The `embeddings__all-MiniLM-L6-v2__hashes.parquet` file is a one to one (row) mapping of the npy file so we know which headline belongs to which embedding. Download created files into data/derived/.

4. `uv run python scripts/build_clean.py` reads the raw files into one table of articles, cleans them, tags them, and saves:
- `articles_clean__clean_v1.parquet`: the main article table, one row per article. It holds the headline, summary, tickers, timestamps and session_date, plus headline_hash to join to the FinBERT scores and embeddings.
- `article_tags__rules_v1.parquet`: has the same articles (joined on id) but only the True/False tag columns. Uses for future filtering.  
This script is what uses alot of what is currently in the src dir (`clean.py`, `tags.py`, `normalize.py`, `session.py`).

5. `uv run python scripts/check_clean.py`: reads the clean table, the tags, and the hash lists from the scores and embeddings, then prints checks.

6. `uv run python scripts/build_index.py` takes articles/tags/scores, builds the daily score, z and 0–100 index for each variant (all, no_templates, core), with and without late edits (6 series), and stacks them into `data/derived/daily_index__v1.parquet`.

7. 
- `uv run python scripts/plot_events.py` takes the built index data and creates plots for a few variations. First we consider only some key events where there was known to be fear. We then consider the core and all data points. Initially the data was very jumpy so we added a smoothing to make the lines more interpretable. `figures/event_days__v1.png` was the initial noise path. `figures/event_days__v1_smooth.png` was smoothed. `figures/event_days__v1_smooth_wider.png` was that same smoothing idea plus the wider time frame.
- `uv run python scripts/plot_event_vix.py` takes it one step further and stacks the vix chart below to see the comparison.

## Additional files (helpers, not crucial to pipeline)

- `test/*py`: run `uv run pytest` for all tests. 

- `scripts/make_label_sample.py` is for creating a csv file that samples from the data set. Manually label tags/sentiment in order to compare against the automated tagging/sentiment.
   - to run: `uv run python scripts/make_label_sample.py`

- `scripts/score_labels.py` is a script used for measuring the precision and accuracy of what I personally hand scored/tagged to what finBERT/(our automated tagging) produced. Markdown file of the results can be found at `notes/label_results.md`.

- `uv run python scripts/make_label_sample.py` will produce `label_sample__v1.csv` inside the `data/derived/` dir. The purpose is to sample from the dataset in order to manually score/tag.

- `uv run python scripts/vix_tests.py` and `uv run python scripts/plot_lags.py` are files that text the correlation between the index and vix. One tests and the other plots the more digestible results. `figures/vix_lag_corr__v1.png` is the graph.