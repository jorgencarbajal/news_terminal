"""The website's data: reads the live database and hands out prices, internals and sectors as JSON, for the React pages in web/.
Input: SITE_DATABASE_URL from .env (the site user: reads everything, changes only homepage_tickers); output: JSON at the /api/... addresses."""
import os
from datetime import date, time, datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

load_dotenv()

NY = ZoneInfo("America/New_York")
SECTORS = {"XLK": "Technology", "XLF": "Financials", "XLV": "Health Care", "XLY": "Cons. Discretionary", "XLP": "Cons. Staples", "XLE": "Energy",
           "XLI": "Industrials", "XLU": "Utilities", "XLB": "Materials", "XLRE": "Real Estate", "XLC": "Communication"}
app = FastAPI()


def connect() -> psycopg.Connection:
    """
    opens a connection to the live database as the site user
    """
    return psycopg.connect(os.environ["SITE_DATABASE_URL"], connect_timeout=10)


def latest_day(conn: psycopg.Connection) -> date:
    """
    returns the newest New York day that has prices, using SPY's half-hour bars
    """
    row = conn.execute("SELECT max(start_at) FROM prices WHERE symbol = 'SPY' AND timeframe = '30min'").fetchone()
    return row[0].astimezone(NY).date()


def day_splits(conn: psycopg.Connection, symbols: list[str], day: date) -> dict[str, float]:
    """
    for each symbol that split on this day, what to multiply yesterday's close by (0.5 for a 2-for-1 split); other symbols are left out
    """
    rows = conn.execute(
        """
        SELECT symbol,
               CASE WHEN action_type = 'stock_dividends' THEN 1 / (raw->>'rate')::float
                    ELSE (raw->>'old_rate')::float / (raw->>'new_rate')::float END
        FROM corporate_actions
        WHERE action_type IN ('forward_splits', 'reverse_splits', 'stock_dividends')
              AND symbol = ANY(%s) AND ex_date = %s
        """,
        (symbols, day),
    ).fetchall()
    return dict(rows)


def price_changes(conn: psycopg.Connection, symbols: list[str], day: date) -> list[dict]:
    """
    returns each symbol's latest price on this day and its change in percent from the close before; None for a symbol without prices that day
    """
    start = datetime.combine(day, time(0), NY)
    latest = dict(conn.execute(
        """
        SELECT DISTINCT ON (symbol) symbol, close FROM prices
        WHERE symbol = ANY(%s) AND timeframe IN ('1day', '30min') AND start_at >= %s AND start_at < %s
        ORDER BY symbol, timeframe, start_at DESC
        """,
        (symbols, start, start + timedelta(days=1)),
    ).fetchall())
    before = dict(conn.execute(
        """
        SELECT DISTINCT ON (symbol) symbol, close FROM prices
        WHERE symbol = ANY(%s) AND timeframe = '1day' AND start_at < %s
        ORDER BY symbol, start_at DESC
        """,
        (symbols, start),
    ).fetchall())
    splits = day_splits(conn, symbols, day)
    changes = []
    for s in symbols:
        change = None
        if s in latest and s in before:
            change = 100 * (latest[s] / (before[s] * splits.get(s, 1)) - 1)
        changes.append({"symbol": s, "price": latest.get(s), "change": change})
    return changes


def vix_change(conn: psycopg.Connection, day: date) -> dict:
    """
    returns the VIX's newest close up to this day from FRED, its change in percent from the close before, and which day it's from
    """
    rows = conn.execute(
        """
        SELECT DISTINCT ON (obs_date) obs_date, value FROM observations
        WHERE source = 'fred' AND series = 'VIXCLS' AND value IS NOT NULL AND obs_date <= %s
        ORDER BY obs_date DESC, vintage DESC
        LIMIT 2
        """,
        (day,),
    ).fetchall()
    (as_of, price), (_, before) = rows
    return {"symbol": "VIX", "price": price, "change": 100 * (price / before - 1), "as_of": as_of}


@app.get("/api/prices")
def prices(day: date | None = None) -> dict:
    """
    returns the day shown, SPY and QQQ for the yellow band, and every ticker on the homepage list, in order
    """
    with connect() as conn:
        day = day or latest_day(conn)
        symbols = [r[0] for r in conn.execute("SELECT symbol FROM homepage_tickers ORDER BY position")]
        
        tickers = []
        for ticker in price_changes(conn, symbols, day):
            if ticker["symbol"] == "VIX":
                ticker = vix_change(conn, day)
            tickers.append(ticker)

        return {"day": day, "band": price_changes(conn, ["SPY", "QQQ"], day), "tickers": tickers}


def latest_internals(conn: psycopg.Connection, day: date) -> dict:
    """
    returns the day's newest market internals for the NYSE and Nasdaq, plus rising minus falling (net) and the volume ratio
    """
    start = datetime.combine(day, time(0), NY)
    rows = conn.execute(
        """
        SELECT exchange, measure, value FROM internals
        WHERE measured_at >= %s AND measured_at < %s
        ORDER BY timeframe DESC, measured_at
        """,
        (start, start + timedelta(days=1)),
    ).fetchall()
    numbers = {"NYSE": {}, "NASDAQ": {}}
    for exchange, measure, value in rows:
        numbers[exchange][measure] = value
    for n in numbers.values():
        if n:
            n["net"] = n["advancing"] - n["declining"]
            up, down = n["up_volume"], n["down_volume"]
            n["volume_ratio"] = up / down if up >= down else -down / up
    return numbers


def net_by_half_hour(conn: psycopg.Connection, day: date) -> dict:
    """
    returns the chart's points: rising minus falling stocks at each half hour of the day, for the NYSE and Nasdaq
    """
    start = datetime.combine(day, time(0), NY)
    rows = conn.execute(
        """
        SELECT exchange, measured_at, sum(CASE WHEN measure = 'advancing' THEN value ELSE -value END)
        FROM internals
        WHERE timeframe = '30min' AND measure IN ('advancing', 'declining') AND measured_at >= %s AND measured_at < %s
        GROUP BY exchange, measured_at
        ORDER BY measured_at
        """,
        (start, start + timedelta(days=1)),
    ).fetchall()
    points = {"NYSE": [], "NASDAQ": []}
    for exchange, measured_at, net in rows:
        points[exchange].append({"time": measured_at.astimezone(NY).strftime("%H:%M"), "net": net})
    return points


@app.get("/api/internals")
def internals(day: date | None = None) -> dict:
    """
    returns the day shown, the newest number for every internals measure, and the points for the rising-minus-falling chart
    """
    with connect() as conn:
        day = day or latest_day(conn)
        return {"day": day, "numbers": latest_internals(conn, day), "chart": net_by_half_hour(conn, day)}


@app.get("/api/sectors")
def sectors(day: date | None = None) -> dict:
    """
    returns the day shown and the 11 sectors with their change for the day, best to worst
    """
    with connect() as conn:
        day = day or latest_day(conn)
        rows = price_changes(conn, list(SECTORS), day)
    for row in rows:
        row["name"] = SECTORS[row["symbol"]]
    return {"day": day, "sectors": sorted(rows, key=lambda row: row["change"] or 0, reverse=True)}


@app.get("/api/status")
def status() -> dict:
    """
    returns whether the market is open right now, and when the newest prices were saved
    """
    with connect() as conn:
        is_open = conn.execute("SELECT EXISTS (SELECT 1 FROM market_days WHERE open_at <= now() AND now() < close_at)").fetchone()[0]
        updated_at = conn.execute("SELECT max(collected_at) FROM prices WHERE symbol = 'SPY'").fetchone()[0]
    return {"open": is_open, "updated_at": updated_at}


@app.put("/api/tickers")
def save_tickers(symbols: list[str]) -> dict:
    """
    replaces the homepage ticker list with this one, in this order; refuses more than 12 tickers, or one without recent prices
    """
    symbols = list(dict.fromkeys(s.strip().upper() for s in symbols))
    if len(symbols) > 12:
        raise HTTPException(400, "The list can hold 12 tickers")
    with connect() as conn:
        for s in symbols:
            found = conn.execute("SELECT 1 FROM prices WHERE symbol = %s AND timeframe = '1day' AND start_at > now() - interval '10 days' LIMIT 1", (s,)).fetchone()
            if s != "VIX" and not found:
                raise HTTPException(400, f"No prices for {s}")
        conn.execute("DELETE FROM homepage_tickers")
        conn.cursor().executemany("INSERT INTO homepage_tickers (symbol, position) VALUES (%s, %s)", [(s, i) for i, s in enumerate(symbols, 1)])
    return {"tickers": symbols}