"""Once a month: the US market's open days for the next year, holidays left out and early closes included.
Input: Alpaca's calendar (live, ALPACA_API_KEY and ALPACA_API_SECRET in .env); output: rows in market_days, and gzipped raw JSON under data/raw/alpaca/calendar/."""
from datetime import datetime, timedelta

from news_terminal.sources import alpaca
from news_terminal.store import db

today = datetime.now(alpaca.NY).date()
rows = alpaca.parse_calendar(alpaca.fetch_calendar(today, today + timedelta(days=365)))

conn = db.connect()
print("saved", db.replace_market_days(conn, rows, today), "market days from", today)
conn.commit()
conn.close()