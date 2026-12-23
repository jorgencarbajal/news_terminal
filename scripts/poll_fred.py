"""One polling pass for FRED: every series in fred.SERIES (last 5 years, every version), plus the release calendar on the morning run.
Input: the FRED API (live, FRED_API_KEY in .env); output: new rows in observations (source fred) and gzipped raw JSON under data/raw/fred/."""
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from news_terminal.sources import fred
from news_terminal.store import db

VERSION = "fred_v1"
LATEST_VERSION = "fred_latest_v1"

NY = ZoneInfo("America/New_York")

conn = db.connect()
now = datetime.now(NY)
today = now.date()

for series in fred.SERIES:
    try:
        rows = fred.parse_observations(fred.fetch_observations(series, today))
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as e:
        print("WARNING", series, "failed:", e if isinstance(e, RuntimeError) else type(e).__name__)
        continue
    version = LATEST_VERSION if series in fred.LATEST_ONLY else VERSION
    added = sum(db.insert_observation(conn, "fred", series, day, value, vintage, version) for day, value, vintage in rows)
    conn.commit()
    if added:
        print("saved", series, added, "numbers")
    time.sleep(1)

if now.hour < 10:
    try:
        fred.fetch_release_dates(today)
    except (requests.RequestException, RuntimeError) as e:
        print("WARNING calendar failed:", e if isinstance(e, RuntimeError) else type(e).__name__)

conn.close()