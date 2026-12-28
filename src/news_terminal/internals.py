"""Market internals: calculations on the saved prices, such as rising vs falling stocks and new 52-week highs vs lows.
Input: the prices and corporate_actions tables; output: numbers for the internals table. Prices are adjusted for splits here, never in the prices table."""
from datetime import date, timedelta, datetime
from math import log, prod

import psycopg
import pandas as pd


def split_factors(conn: psycopg.Connection) -> dict[str, dict[date, float]]:
    """
    for each stock, its split days and what to multiply all earlier prices by (0.1 for a 10-for-1 split); skips splits the price never showed
    """
    renames = conn.execute("SELECT symbol, raw->>'new_symbol', process_date FROM corporate_actions WHERE action_type = 'name_changes' ORDER BY process_date").fetchall()
    splits = conn.execute(
        """
        SELECT symbol, ex_date,
               CASE WHEN action_type = 'stock_dividends' THEN 1 / (raw->>'rate')::float
                    ELSE (raw->>'old_rate')::float / (raw->>'new_rate')::float END
        FROM corporate_actions
        WHERE action_type IN ('forward_splits', 'reverse_splits', 'stock_dividends')
        """
    ).fetchall()

    symbols = []
    for symbol, ex_date, _ in splits:
        for old, new, day in renames:
            if old == symbol and day >= ex_date:
                symbol = new
        symbols.append(symbol)

    rows = conn.execute(
        """
        SELECT s.symbol, s.ex_date, s.factor, after.open / before.close
        FROM unnest(%s::text[], %s::date[], %s::float[]) AS s(symbol, ex_date, factor)
        CROSS JOIN LATERAL (SELECT close FROM prices WHERE symbol = s.symbol AND timeframe = '1day' AND start_at < s.ex_date ORDER BY start_at DESC LIMIT 1) AS before
        CROSS JOIN LATERAL (SELECT open FROM prices WHERE symbol = s.symbol AND start_at >= s.ex_date ORDER BY start_at LIMIT 1) AS after
        """,
        (symbols, [s[1] for s in splits], [s[2] for s in splits]),
    ).fetchall()

    factors = {}
    for symbol, ex_date, factor, jump in rows:
        small = abs(log(factor)) < 0.25
        if small or abs(log(jump / factor)) < abs(log(jump)):
            factors.setdefault(symbol, {})[ex_date] = factor
    return factors


def load_daily(conn: psycopg.Connection, start: date, end: date, factors: dict[str, dict[date, float]]) -> pd.DataFrame:
    """
    loads the daily bars from start up to (not including) end, leaving out days a stock didn't trade, with prices adjusted for splits
    """
    rows = conn.execute(
        """
        SELECT symbol, (start_at AT TIME ZONE 'America/New_York')::date, high, low, close, vwap, volume
        FROM prices
        WHERE timeframe = '1day' AND start_at >= %s AND start_at < %s AND volume > 0
        ORDER BY symbol, start_at
        """,
        (start, end),
    ).fetchall()
    daily = pd.DataFrame(rows, columns=["symbol", "day", "high", "low", "close", "vwap", "volume"])
    multiplier = [prod(factor for ex_date, factor in factors.get(symbol, {}).items() if day < ex_date) for symbol, day in zip(daily["symbol"], daily["day"])]
    for column in ["high", "low", "close", "vwap"]:
        daily[column] *= multiplier
    return daily


def load_today(conn: psycopg.Connection, start: datetime, end: datetime) -> pd.DataFrame:
    """
    adds up the 30-minute bars between start and end into one row per stock: high, low, latest price, average price and volume so far
    """
    rows = conn.execute(
        """
        SELECT symbol, max(high), min(low), (array_agg(close ORDER BY start_at DESC))[1], sum(vwap * volume) / sum(volume), sum(volume)::bigint
        FROM prices
        WHERE timeframe = '30min' AND start_at >= %s AND start_at < %s
        GROUP BY symbol
        """,
        (start, end),
    ).fetchall()
    return pd.DataFrame(rows, columns=["symbol", "high", "low", "close", "vwap", "volume"]).set_index("symbol")


def levels(daily: pd.DataFrame, day: date) -> pd.DataFrame:
    """
    for each stock, what it looked like before the given day: last close, 52-week high and low, days traded in that year, and 50- and 200-day averages
    """
    past = daily[(daily["day"] >= day - timedelta(days=365)) & (daily["day"] < day)]
    stocks = past.groupby("symbol")
    table = pd.DataFrame({"prev_close": stocks["close"].last(), "high_52w": stocks["high"].max(), "low_52w": stocks["low"].min(), "days": stocks.size()})
    for n in [50, 200]:
        table[f"avg_{n}"] = stocks.tail(n).groupby("symbol")["close"].mean().where(table["days"] >= n)
    return table


def breadth(now: pd.DataFrame, table: pd.DataFrame, exchanges: dict[str, str]) -> list[tuple[str, str, float]]:
    """
    compares each stock's day so far with its levels and returns (exchange, measure, value) rows for the NYSE and Nasdaq
    """
    stocks = now.join(table, how="inner")
    stocks["exchange"] = stocks.index.map(exchanges)
    rows = []
    for exchange in ["NYSE", "NASDAQ"]:
        s = stocks[stocks["exchange"] == exchange]
        up, down = s[s["close"] > s["prev_close"]], s[s["close"] < s["prev_close"]]
        year = s[s["days"] >= 240]
        measures = {
            "advancing": len(up),
            "declining": len(down),
            "up_volume": up["volume"].sum(),
            "down_volume": down["volume"].sum(),
            "new_highs": (year["high"] > year["high_52w"]).sum(),
            "new_lows": (year["low"] < year["low_52w"]).sum(),
            "pct_above_vwap": 100 * (s["close"] > s["vwap"]).mean(),
            "pct_above_avg_50": 100 * (s["close"] > s["avg_50"]).sum() / s["avg_50"].notna().sum(),
            "pct_above_avg_200": 100 * (s["close"] > s["avg_200"]).sum() / s["avg_200"].notna().sum(),
        }
        rows += [(exchange, name, float(value)) for name, value in measures.items()]
    return rows