"""One-off: fills the internals table for the past: one value per day since December 29, 2025, plus every half hour for the days that have 30-minute bars.
Input: the prices and corporate_actions tables and Alpaca's stock list; output: rows in internals. Safe to run again."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from news_terminal import internals
from news_terminal.sources import alpaca
from news_terminal.store import db

VERSION = "internals_v1"
NY = ZoneInfo("America/New_York")
START = date(2025, 12, 29)    # the first market day with a full year of daily bars before it
HALF_HOURS = date(2026, 12, 21)    # the first day with 30-minute bars

conn = db.connect()
today = datetime.now(NY).date()
exchanges = alpaca.fetch_exchanges(today)
daily = internals.load_daily(conn, START - timedelta(days=367), today + timedelta(days=1), internals.split_factors(conn))
print(len(daily), "daily bars loaded")

for day in sorted(daily["day"].unique()):
    if day < START:
        continue
    table = internals.levels(daily, day)
    now = daily[daily["day"] == day].set_index("symbol")[["high", "low", "close", "vwap", "volume"]]
    midnight = datetime.combine(day, time(0), NY)
    added = db.insert_internals(conn, internals.breadth(now, table, exchanges), "1day", midnight, VERSION)
    if day >= HALF_HOURS:
        market_open = midnight.replace(hour=9, minute=30)
        for n in range(1, 14):
            end = market_open + timedelta(minutes=30 * n)
            now = internals.load_today(conn, market_open, end)
            added += db.insert_internals(conn, internals.breadth(now, table, exchanges), "30min", end, VERSION)
    conn.commit()
    print(day, "saved", added)

conn.close()