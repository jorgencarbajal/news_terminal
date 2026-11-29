"""Plot the main VIX correlation (Pearson r) against lag for each variant.

Reads the test table from scripts/vix_tests.py and keeps the 18 main tests
(pearson, late edits kept, extreme days kept). The shaded band is about where
a correlation stops being significant at p < 0.05 (+-1.96 / sqrt(n)).

Run from the repo root:
    uv run python scripts/plot_lags.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

RESULTS_PATH = "results/vix_tests__v1.csv"
OUT_PATH = "figures/vix_lag_corr__v1.png"
COLORS = {"all": "#257de0", "no_templates": "#f47230", "core": "#00b894"}

results = pd.read_csv(RESULTS_PATH)
main = results[(results["method"] == "pearson") & ~results["drop_late"] & ~results["drop_extreme"]]

band = 1.96 / main["n"].min() ** 0.5

fig, ax = plt.subplots(figsize=(7, 4.5))
ax.axhspan(-band, band, color="gray", alpha=0.15, label="not significant (p > 0.05)")
ax.axhline(0, color="gray", linewidth=1)

for variant, color in COLORS.items():
    rows = main[main["variant"] == variant].sort_values("lag")
    ax.plot(rows["lag"], rows["r"], color=color, linewidth=2, marker="o", label=variant)

ax.set_xlabel("Lag k (index change on day t vs. VIX change on day t + k)")
ax.set_ylabel("Pearson r")
ax.set_title("News index vs. VIX: daily changes, 2015-2026")
ax.set_xticks(range(6))
ax.legend(loc="lower right")
fig.tight_layout()

Path(OUT_PATH).parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT_PATH, dpi=150)
print(f"wrote {OUT_PATH}")
