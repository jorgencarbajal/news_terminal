import pandas as pd
from scipy.stats import pearsonr, spearmanr
from pathlib import Path

INDEX_PATH = "data/derived/daily_index__v1.parquet"
VIX_PATH = "data/raw/fred/VIXCLS.csv"
OUT_PATH = "results/vix_tests__v1.csv"
LAGS = range(6)

# read the csv and convert the dates into the correct format; rename and drop missing values
vix = pd.read_csv(VIX_PATH, parse_dates=["observation_date"])
vix = vix.rename(columns={"observation_date": "session_date", "VIXCLS": "vix"}).dropna()

# read the index into df; merge with vix so only the sessions with vix stay;
idx = pd.read_parquet(INDEX_PATH)
df = idx.merge(vix, on="session_date", how="inner")
df = df.sort_values(["variant", "drop_late", "session_date"])

groups = df.groupby(["variant", "drop_late"])
df["dz"] = groups["z"].diff()
df["dvix"] = groups["vix"].diff()

# find the extreme days that we will cutout
cutoff = df.loc[df["dz"].notna(), "dvix"].abs().quantile(0.99)
print(f"extreme-day cutoff: |dVIX| > {cutoff:.2f}")

rows = []
for (variant, drop_late), g in df.groupby(["variant", "drop_late"]):
    for lag in LAGS:
        pairs = pd.DataFrame({"x": g["dz"], "y": g["dvix"].shift(-lag)}).dropna()
        for method, corr_fn in [("pearson", pearsonr), ("spearman", spearmanr)]:
            for drop_extreme in [False, True]:
                if drop_extreme:
                    used = pairs[pairs["y"].abs() <= cutoff]
                else:
                    used = pairs
                r, p = corr_fn(used["x"], used["y"])
                rows.append({"variant": variant, "drop_late": drop_late, "lag": lag, "method": method,
                             "drop_extreme": drop_extreme, "n": len(used), "r": r, "p": p})

results = pd.DataFrame(rows)
Path(OUT_PATH).parent.mkdir(parents=True, exist_ok=True)
results.to_csv(OUT_PATH, index=False)
print(f"wrote {OUT_PATH}: {len(results)} tests")

main = results[(results["method"] == "pearson") & ~results["drop_late"] & ~results["drop_extreme"]]
print(main.pivot(index="lag", columns="variant", values="r").round(3))
print(main.pivot(index="lag", columns="variant", values="p").round(4))