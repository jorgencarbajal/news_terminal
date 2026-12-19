"""One-off: load the old ICE BofA high-yield spread file (1996-12-31 to 2026-09-08, from an earlier project) into observations as raw history before FRED's 3-year window.
Input: data/raw/fred/history/BAMLH0A0HYM2.csv (copied in untouched); output: rows in observations, source fred, vintage = observation date (FRED's own convention for this daily series).
Safe to rerun: insert_observation skips numbers already saved, and the days that overlap FRED's window match FRED exactly (checked 2026-12-18)."""
import csv
from datetime import date

from news_terminal.sources import fred
from news_terminal.store import db

VERSION = "fred_v1"
SERIES = "BAMLH0A0HYM2"
PATH = fred.FRED_DIR / "history" / f"{SERIES}.csv"

conn = db.connect()
added = 0
with open(PATH, newline="") as f:
    for row in csv.DictReader(f):
        day = date.fromisoformat(row["observation_date"])
        value = float(row[SERIES]) if row[SERIES] else None
        added += db.insert_observation(conn, "fred", SERIES, day, value, day, VERSION)
conn.commit()
conn.close()
print(f"saved {added} {SERIES} numbers from {PATH}")
