"""One-off: two years of Alpaca history for the market internals: corporate actions first, then daily bars for every stock, including ones that closed since.
Input: Alpaca's API (ALPACA_API_KEY and ALPACA_API_SECRET in .env); output: rows in corporate_actions and prices (1day), and gzipped raw JSON under data/raw/alpaca/. Safe to stop and run again."""
import re
from datetime import date, time, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from news_terminal.sources import alpaca
from news_terminal.store import db

VERSION = "alpaca_v1"
NY = ZoneInfo("America/New_York")
START = date(2024, 12, 27)
END = date(2026, 12, 20)    # poll_alpaca.py has every day from December 21, 2026

conn = db.connect()
today = datetime.now(NY).date()

day = START
while day <= today:
    last = min(day + timedelta(days=29), today)
    actions = alpaca.parse_actions(alpaca.fetch_actions(day, last))
    actions = [a for a in actions if (a["ex_date"] or a["process_date"]) <= today]

    print("corporate actions", day, "to", last, "saved", db.insert_corporate_actions(conn, actions, "alpaca", VERSION), "of", len(actions))

    conn.commit()
    day = last + timedelta(days=1)

closed = conn.execute("SELECT DISTINCT symbol FROM corporate_actions WHERE action_type LIKE '%merger%' OR action_type = 'worthless_removals'").fetchall()
closed = {symbol for (symbol,) in closed if re.fullmatch(r"[A-Z]+(\.[A-Z]+)*", symbol)}

start = datetime.combine(START, time(0), NY)
end = datetime.combine(END, time(23, 59), NY)

done = {symbol for (symbol,) in conn.execute("SELECT DISTINCT symbol FROM prices WHERE timeframe = '1day' AND start_at < %s", (end,))}
symbols = sorted((set(alpaca.fetch_symbols(today)) | closed) - done)

print(len(symbols), "symbols to do,", len(done), "already done")

for i in range(0, len(symbols), alpaca.CHUNK):
    group = symbols[i:i + alpaca.CHUNK]
    try:
        rows = alpaca.parse_bars(alpaca.fetch_bars(group, "1Day", start, end))
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as e:
        print("WARNING", group[0], "to", group[-1], "failed:", e if isinstance(e, RuntimeError) else type(e).__name__)
        continue
    print(group[0], "to", group[-1], "saved", db.insert_prices(conn, rows, "1day", "alpaca", VERSION), "of", len(rows))
    conn.commit()

conn.close()