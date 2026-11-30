"""Export the website's seed data: small CSVs of aggregates, no headlines.

Reads the derived parquet files, the FRED VIX csv, the VIX test results and
web/events.toml, and writes web/seed/*.csv. Those CSVs are committed to git and
loaded into MySQL on Kepler by `python -m markets_api.load_seed` (in web/).

Everything here is an aggregate (index values, VIX closes, r/p/n, topic
keywords and weekly shares). Headline text never leaves data/derived/: the
topic tables' `examples` and `name` columns are dropped, and a guard checks it.

Event-window r is computed exactly like scripts/plot_event_vix.py: z per
variant, VIX restricted to index sessions, inner join, daily changes on the
FULL series, then slice the chart window and run Pearson on the non-null pairs.

Run from the repo root:
    uv run python scripts/export_site_seed.py
"""

import csv
import math
import tomllib
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from scipy.stats import pearsonr

INDEX_PATH = "data/derived/daily_index__v2.parquet"
VIX_PATH = "data/raw/fred/VIXCLS.csv"
TESTS_PATH = "results/vix_tests__v1.csv"
TOPICS_DIR = Path("data/derived/topics")
TOPICS_VERSION = "v2"
EVENTS_PATH = Path("web/events.toml")
SEED_DIR = Path("web/seed")
VARIANTS = ["all", "core"]

# r values the export must reproduce (rounded to 2 decimals): the 3 presentation
# events come from figures/event_vix__v1.png, the other 5 from a check run.
EXPECTED = {
    "china2015": (-0.25, -0.21, 64),
    "dec2018": (-0.39, -0.29, 60),
    "covid": (-0.45, -0.44, 62),
    "gamestop": (-0.02, -0.18, 61),
    "ukraine": (-0.13, -0.07, 63),
    "svb": (-0.43, -0.31, 41),
    "yen2024": (-0.15, -0.29, 63),
    "tariffs": (-0.05, -0.08, 43),
}
FORBIDDEN_COLUMNS = {"examples", "name", "headline"}


def write_csv(filename: str, df: pd.DataFrame) -> None:
    """Write one seed file: header row, ISO dates, empty string for nulls."""
    bad = FORBIDDEN_COLUMNS & set(df.columns)
    # events.csv has an event `name` (not headline text), so only topic files are checked for `name`
    if filename != "events.csv":
        assert not bad, f"{filename}: refusing to export headline columns {bad}"
    else:
        assert not (bad - {"name"}), f"{filename}: refusing to export headline columns {bad}"
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].dt.strftime("%Y-%m-%d")
    out.to_csv(SEED_DIR / filename, index=False, na_rep="", quoting=csv.QUOTE_MINIMAL)


def main() -> None:
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    events = tomllib.loads(EVENTS_PATH.read_text(encoding="utf-8"))["event"]
    assert len(events) == 8, f"expected 8 events, found {len(events)}"

    # --- index_daily: every row, warm-up NaNs included -------------------------
    idx = pd.read_parquet(INDEX_PATH)
    idx["session_date"] = pd.to_datetime(idx["session_date"])
    idx = idx.sort_values(["session_date", "variant"])
    data_through = idx["session_date"].max()
    write_csv("index_daily.csv", idx[["session_date", "variant", "n_articles", "score", "z", "index_0_100"]])

    # --- vix_daily: non-blank closes over the index's date range ---------------
    vix = pd.read_csv(VIX_PATH, parse_dates=["observation_date"])
    vix = vix.rename(columns={"observation_date": "obs_date", "VIXCLS": "vix_close"}).dropna()
    vix = vix[vix["obs_date"].between(idx["session_date"].min(), data_through)]
    write_csv("vix_daily.csv", vix[["obs_date", "vix_close"]])

    # --- event-window r, same method as plot_event_vix.py ----------------------
    z_wide = idx.pivot(index="session_date", columns="variant", values="z")
    vix_s = vix.set_index("obs_date")["vix_close"]
    vix_s = vix_s[vix_s.index.isin(z_wide.index)].rename("vix")
    changes = z_wide.join(vix_s, how="inner").diff()

    stats_rows, event_rows = [], []
    for e in events:
        slug = e["slug"]
        start, end = pd.Timestamp(e["chart_start"]), pd.Timestamp(e["chart_end"])
        window = changes.loc[start:end]
        for variant in VARIANTS:
            pair = window[[variant, "vix"]].dropna()
            r, p = pearsonr(pair[variant], pair["vix"])
            stats_rows.append({"slug": slug, "variant": variant, "r": r, "p": p, "n": len(pair)})

        # VIX peak inside the chart window
        vix_window = vix_s.loc[start:end]
        event_rows.append({
            "slug": slug,
            "name": e["name"],
            "event_day": pd.Timestamp(e["event_day"]),
            "chart_start": start,
            "chart_end": end,
            "topic_start": pd.Timestamp(e["topic_start"]),
            "topic_end": pd.Timestamp(e["topic_end"]),
            "hover": e["hover"].strip(),
            "summary": " ".join(e["summary"].split()),
            "vix_peak": vix_window.max(),
            "vix_peak_date": vix_window.idxmax(),
        })

    stats = pd.DataFrame(stats_rows)
    events_df = pd.DataFrame(event_rows).sort_values("event_day").reset_index(drop=True)
    events_df["sort_order"] = range(1, len(events_df) + 1)

    # guard: the r values must match the presentation / check run
    print("event-window r (daily changes, Pearson):")
    for slug, (r_all, r_core, n) in EXPECTED.items():
        got = stats[stats["slug"] == slug].set_index("variant")
        line = f"  {slug:10s} r(all) {got.loc['all', 'r']:+.2f}  r(core) {got.loc['core', 'r']:+.2f}  n {got.loc['all', 'n']}"
        print(line)
        assert round(got.loc["all", "r"], 2) == r_all, f"{slug}: r(all) {got.loc['all', 'r']:.4f} != {r_all}"
        assert round(got.loc["core", "r"], 2) == r_core, f"{slug}: r(core) {got.loc['core', 'r']:.4f} != {r_core}"
        assert got.loc["all", "n"] == n and got.loc["core", "n"] == n, f"{slug}: n mismatch"

    for e in event_rows:
        assert len(e["hover"]) <= 90, f"{e['slug']}: hover is {len(e['hover'])} chars (max 90)"
    write_csv("events.csv", events_df)
    write_csv("event_stats.csv", stats)

    # --- topics: top 5 per event + their weekly shares -------------------------
    topic_parts, week_parts = [], []
    for e in events:
        slug = e["slug"]
        info = pd.read_parquet(TOPICS_DIR / f"event_topics__{slug}__{TOPICS_VERSION}.parquet")
        top = info[info["top_rank"].notna()].copy()
        assert len(top) == 5, f"{slug}: expected 5 top topics, found {len(top)}"
        top["slug"] = slug
        top = top.rename(columns={"topic": "topic_id"})
        top["top_rank"] = top["top_rank"].astype(int)
        topic_parts.append(top[["slug", "topic_id", "top_rank", "keywords", "size", "mean_score", "pull"]])

        weekly = pd.read_parquet(TOPICS_DIR / f"event_topics_weekly__{slug}__{TOPICS_VERSION}.parquet")
        weekly["week"] = pd.to_datetime(weekly["week"])
        # guard: weeks end on the Friday on/after a date inside the topic window
        lo = pd.Timestamp(e["topic_start"])
        hi = pd.Timestamp(e["topic_end"]) + pd.Timedelta(days=6)
        assert weekly["week"].between(lo, hi).all(), f"{slug}: weekly rows outside the topic window"
        assert set(weekly["topic"]) == set(top["topic_id"]), f"{slug}: weekly topics != top 5"
        weekly["slug"] = slug
        weekly = weekly.rename(columns={"topic": "topic_id", "week": "week_end"})
        week_parts.append(weekly[["slug", "topic_id", "week_end", "n", "share", "mean_score"]])

    topics = pd.concat(topic_parts, ignore_index=True)
    weeks = pd.concat(week_parts, ignore_index=True)
    write_csv("event_topics.csv", topics)
    write_csv("event_topic_weeks.csv", weeks)

    # --- full-sample VIX test results ------------------------------------------
    tests = pd.read_csv(TESTS_PATH)
    write_csv("vix_tests.csv", tests)

    # --- meta ------------------------------------------------------------------
    first_valid = idx.loc[idx["index_0_100"].notna(), "session_date"].min()
    meta = pd.DataFrame([
        {"k": "data_through", "v": data_through.strftime("%Y-%m-%d")},
        {"k": "first_session", "v": first_valid.strftime("%Y-%m-%d")},
        {"k": "index_version", "v": Path(INDEX_PATH).stem},
        {"k": "topics_version", "v": TOPICS_VERSION},
        {"k": "exported_at", "v": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
    ])
    write_csv("meta.csv", meta)

    # --- summary ---------------------------------------------------------------
    print(f"\nwrote {SEED_DIR}/ (data through {data_through.date()}):")
    total = 0
    for path in sorted(SEED_DIR.glob("*.csv")):
        rows = sum(1 for _ in open(path, encoding="utf-8")) - 1
        size = path.stat().st_size
        total += size
        print(f"  {path.name:24s} {rows:6d} rows  {size / 1024:7.1f} KB")
    print(f"  {'total':24s} {'':11s} {total / 1024:7.1f} KB")

    main_rows = tests[(tests["method"] == "pearson") & (tests["lag"] == 0)
                      & ~tests["drop_late"] & ~tests["drop_extreme"] & tests["variant"].isin(VARIANTS)]
    print("\nsame-day Pearson (home page table):")
    for _, row in main_rows.iterrows():
        print(f"  {row['variant']:5s} r {row['r']:+.3f}  p {row['p']:.2g}  n {row['n']}")
    assert not math.isnan(main_rows["r"].sum())


if __name__ == "__main__":
    main()
