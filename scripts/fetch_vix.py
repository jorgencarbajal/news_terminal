from pathlib import Path
import requests

# url and output path
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS"
OUT_PATH = Path("data/raw/fred/VIXCLS.csv")

# incase the file exists
if OUT_PATH.exists():
    print(f"{OUT_PATH} already exists, skipping download")
    raise SystemExit

# package the request and throw error if one occurred
resp = requests.get(URL, timeout=60)
resp.raise_for_status()

# create the dir and write to the file
OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
OUT_PATH.write_bytes(resp.content)

lines = resp.text.splitlines()
print(f"{len(lines) - 1:,} rows, first: {lines[1]}, last: {lines[-1]}")
print(f"wrote {OUT_PATH} ({OUT_PATH.stat().st_size / 1e3:.0f} KB)")