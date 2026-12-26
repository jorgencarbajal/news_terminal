"""One polling pass for Alpaca: before 17:00 New York time, the last two 30-minute bars for every stock; after that, the evening run: full-day bars, daily bars and corporate actions.
Input: Alpaca's API (live, ALPACA_API_KEY and ALPACA_API_SECRET in .env); output: new rows in prices and corporate_actions, and gzipped raw JSON under data/raw/alpaca/."""
from datetime import time, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from news_terminal.sources import alpaca
from news_terminal.store import db

VERSION = "alpaca_v1"
NY = ZoneInfo("America/New_York")

conn = db.connect()
now = datetime.now(NY)
today = now.date() # 17, 47 minutes of the hour
ready = now - timedelta(minutes=16) # 01 and 31 of the hour
symbols = alpaca.fetch_symbols(today)


def save_bars(timeframe: str, start: datetime, end: datetime) -> bool:
    """
    downloads and saves the bars between start and end for every symbol; returns False if the download failed
    """
    try:
        rows = alpaca.parse_bars(alpaca.fetch_bars(symbols, timeframe, start, end))
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as e:
        print("WARNING", timeframe, start, "failed:", e if isinstance(e, RuntimeError) else type(e).__name__)
        return False
    added = db.insert_prices(conn, rows, timeframe.lower(), "alpaca", VERSION)
    conn.commit()
    print("saved", added, "of", len(rows), timeframe, "bars from", start)
    return True


if now.hour < 17:
    end = ready.replace(minute=ready.minute // 30 * 30, second=0, microsecond=0)
    start = max(end - timedelta(hours=1), datetime.combine(today, time(9, 30), NY))
    save_bars("30Min", start, end - timedelta(seconds=1))
else:
    for back in range(5, -1, -1):
        midnight = datetime.combine(today - timedelta(days=back), time(0), NY)
        done = conn.execute("SELECT 1 FROM prices WHERE symbol = 'SPY' AND timeframe = '1day' AND start_at = %s", (midnight,)).fetchone()
        if midnight.weekday() >= 5 or done:
            continue
        if save_bars("30Min", midnight.replace(hour=9, minute=30), midnight.replace(hour=15, minute=59)):
            save_bars("1Day", midnight, min(midnight.replace(hour=23, minute=59), ready))

    try:
        actions = alpaca.parse_actions(alpaca.fetch_actions(today - timedelta(days=7), today + timedelta(days=60)))
        actions = [a for a in actions if (a["ex_date"] or a["process_date"]) <= today]
        print("saved", db.insert_corporate_actions(conn, actions, "alpaca", VERSION), "of", len(actions), "corporate actions")
        conn.commit()
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as e:
        print("WARNING corporate actions failed:", e if isinstance(e, RuntimeError) else type(e).__name__)

conn.close()