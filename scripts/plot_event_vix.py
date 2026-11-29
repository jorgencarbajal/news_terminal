"""Exploratory: the index and VIX side by side around the three event windows.

Top row: the index (0-100) per event, daily line faded and a 5-session trailing
average in bold, for `all` and `core`. Bottom row: VIX close for the same
sessions, on its own axis (no dual y-axis).

Each panel title shows the window's Pearson r on daily changes (dz vs. dVIX,
same day), computed the same way as the main test in scripts/vix_tests.py.
This is a closer look, not a test: the windows were chosen before the VIX
results, but crisis windows have big swings and only ~40-60 sessions, so their r
will naturally be larger than the full-sample r (about -0.11).

Run from the repo root:
    uv run python scripts/plot_event_vix.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from scipy.stats import pearsonr

INDEX_PATH = "data/derived/daily_index__v1.parquet"
VIX_PATH = "data/raw/fred/VIXCLS.csv"
OUT_PATH = "figures/event_vix__v1.png"
# wider windows (~7 months)
# EVENTS = [
#     ("COVID crash", "2019-12-01", "2020-06-30", "2020-03-16"),
#     ("SVB collapse", "2022-12-01", "2023-06-30", "2023-03-10"),
#     ("April 2025 tariffs", "2025-01-01", "2025-07-31", "2025-04-03"),
# ]
# tighter windows (~3 months), same as event_days__v1_smooth
EVENTS = [
    ("COVID crash", "2020-02-01", "2020-04-30", "2020-03-16"),
    ("SVB collapse", "2023-02-15", "2023-04-15", "2023-03-10"),
    ("April 2025 tariffs", "2025-03-15", "2025-05-15", "2025-04-03"),
]
COLORS = {"all": "#257de0", "core": "#00b894"}
VIX_COLOR = "#444444"

# index: main version only (late edits kept), one column per variant
idx = pd.read_parquet(INDEX_PATH)
idx = idx[~idx["drop_late"]]
index_wide = idx.pivot(index="session_date", columns="variant", values="index_0_100")
z_wide = idx.pivot(index="session_date", columns="variant", values="z")
smooth = index_wide.rolling(5).mean()

# VIX: drop blank days, keep only dates that are sessions in the index
vix = pd.read_csv(VIX_PATH, parse_dates=["observation_date"])
vix = vix.rename(columns={"observation_date": "session_date", "VIXCLS": "vix"}).dropna()
vix = vix.set_index("session_date")["vix"]
vix = vix[vix.index.isin(index_wide.index)]

# daily changes on sessions that have both z and VIX (same as the main test)
both = z_wide.join(vix, how="inner")
changes = both.diff()

fig, axes = plt.subplots(2, 3, figsize=(15, 7), sharex="col", sharey="row",
                         gridspec_kw={"height_ratios": [2, 1]})

for col, (title, start, end, day) in enumerate(EVENTS):
    top = axes[0, col]
    bottom = axes[1, col]
    window = index_wide.loc[start:end]
    window_smooth = smooth.loc[start:end]
    window_vix = vix.loc[start:end]
    window_changes = changes.loc[start:end]

    # window r on daily changes, same day, for each variant
    r_text = []
    for variant in COLORS:
        pair = window_changes[[variant, "vix"]].dropna()
        r, p = pearsonr(pair[variant], pair["vix"])
        r_text.append(f"r({variant}) = {r:.2f}")
        print(f"{title:20s} {variant:5s} r = {r:+.3f}  p = {p:.4f}  n = {len(pair)}")

    for variant, color in COLORS.items():
        top.plot(window.index, window[variant], color=color, linewidth=1, alpha=0.25)
        top.plot(window_smooth.index, window_smooth[variant], color=color, linewidth=2, label=variant)
    top.axhline(50, color="gray", linewidth=1)
    top.axvline(pd.Timestamp(day), color="black", linestyle="--", linewidth=1)
    top.set_title(f"{title}\n{', '.join(r_text)} (daily changes)")

    bottom.plot(window_vix.index, window_vix, color=VIX_COLOR, linewidth=2)
    bottom.axvline(pd.Timestamp(day), color="black", linestyle="--", linewidth=1)
    bottom.tick_params(axis="x", rotation=45)

axes[0, 0].set_ylabel("Fear/greed index (0-100)")
axes[0, 0].set_ylim(0, 100)
axes[0, 0].legend(loc="lower left")
axes[1, 0].set_ylabel("VIX close")
fig.tight_layout()

Path(OUT_PATH).parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT_PATH, dpi=150)
print(f"wrote {OUT_PATH}")
