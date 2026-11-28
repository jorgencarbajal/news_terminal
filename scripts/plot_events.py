import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

INDEX_PATH = "data/derived/daily_index__v1.parquet"
# OUT_PATH = "figures/event_days__v1.png"
# OUT_PATH = "figures/event_days__v1_smooth.png"
OUT_PATH = "figures/event_days__v1_smooth_wider.png"
# initial tight window
# EVENTS = [
#     ("COVID crash", "2020-02-01", "2020-04-30", "2020-03-16"),
#     ("SVB collapse", "2023-02-15", "2023-04-15", "2023-03-10"),
#     ("April 2025 tariffs", "2025-03-15", "2025-05-15", "2025-04-03"),
# ]
EVENTS = [
    ("COVID crash", "2019-12-01", "2020-06-30", "2020-03-16"),
    ("SVB collapse", "2022-12-01", "2023-06-30", "2023-03-10"),
    ("April 2025 tariffs", "2025-01-01", "2025-07-31", "2025-04-03"),
]
# COLORS = {"all": "#257de0", "no_templates": "#f47230", "core": "#00b894"}
COLORS = {"all": "#257de0", "core": "#00b894"}

idx = pd.read_parquet(INDEX_PATH)
idx = idx[~idx["drop_late"]]
wide = idx.pivot(index="session_date", columns="variant", values="index_0_100")
# smooth = wide.rolling(5).mean()
smooth = wide.rolling(10).mean()

fig, axes = plt.subplots(1, 3, figsize=(15, 4.5), sharey=True)

# original and noisy no smoothening
# for ax, (title, start, end, day) in zip(axes, EVENTS):
#     window = wide.loc[start:end]
#     for variant, color in COLORS.items():
#         ax.plot(window.index, window[variant], color=color, linewidth=2, label=variant)
for ax, (title, start, end, day) in zip(axes, EVENTS):
    window = wide.loc[start:end]
    window_smooth = smooth.loc[start:end]
    for variant, color in COLORS.items():
        ax.plot(window.index, window[variant], color=color, linewidth=1, alpha=0.25)
        ax.plot(window_smooth.index, window_smooth[variant], color=color, linewidth=2, label=variant)

    ax.axhline(50, color="gray", linewidth=1)
    ax.axvline(pd.Timestamp(day), color="black", linestyle="--", linewidth=1)
    ax.set_title(title)
    ax.tick_params(axis="x", rotation=45)

axes[0].set_ylabel("Fear/greed index (0-100)")
axes[0].set_ylim(0, 100)
axes[0].legend(loc="lower left")
fig.tight_layout()

Path(OUT_PATH).parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT_PATH, dpi=150)
print(f"wrote {OUT_PATH}")