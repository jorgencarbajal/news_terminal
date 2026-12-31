"""Checks api.py against the real numbers for Wednesday, December 23, 2026. Most tests read the live database, so they need the tunnel
(ssh -N kepler-db) and are skipped without it. Nothing is ever saved: every test's changes are undone."""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient

from news_terminal import api

DAY = "2026-12-23"
client = TestClient(api.app)


# one connection to the live database for all tests in this file
@pytest.fixture(scope="module")
def live():
    try:
        conn = psycopg.connect(api.os.environ["SITE_DATABASE_URL"], connect_timeout=3)
    except (KeyError, psycopg.OperationalError):
        pytest.skip("live database not reachable (is the tunnel open?)")
    yield conn
    conn.close()


# makes api.py use that connection without ever committing, and undoes everything after each test
@pytest.fixture
def conn(live, monkeypatch):
    @contextmanager
    def connect():
        yield live

    monkeypatch.setattr(api, "connect", connect)
    yield live
    live.rollback()


# a stand-in for the database: hands out the given rows
class FakeConn:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params=None):
        return self

    def fetchall(self):
        return self.rows


def rounded(rows):
    return {row["symbol"]: round(row["change"], 2) for row in rows}


# ---------- prices ----------

def test_prices_band(conn):
    result = client.get("/api/prices", params={"day": DAY}).json()
    assert result["day"] == DAY
    assert rounded(result["band"]) == {"SPY": 0.79, "QQQ": 1.21}


# without a day, the page gets the newest one
def test_prices_latest_day(conn):
    assert client.get("/api/prices").json()["day"] == api.latest_day(conn).isoformat()


def test_prices_refuses_a_bad_day():
    assert client.get("/api/prices", params={"day": "hello"}).status_code == 422


# XLK split 2-for-1 that day: without the fix the change would be -49.6%
def test_split_is_not_a_crash(conn):
    day = date(2025, 12, 5)
    assert api.day_splits(conn, ["XLK", "SPY"], day) == {"XLK": 0.5}
    assert rounded(api.price_changes(conn, ["XLK"], day)) == {"XLK": 0.73}


# a symbol without prices stays in the list, so the order isn't broken
def test_symbol_without_prices(conn):
    rows = api.price_changes(conn, ["SPY", "VIX"], date(2026, 12, 23))
    assert rows[1] == {"symbol": "VIX", "price": None, "change": None}


def test_vix(conn):
    vix = api.vix_change(conn, date(2026, 12, 23))
    assert (vix["price"], round(vix["change"], 2), vix["as_of"]) == (15.68, -9.63, date(2026, 12, 23))


# ---------- internals ----------

def test_internals_numbers(conn):
    numbers = client.get("/api/internals", params={"day": DAY}).json()["numbers"]
    nyse, nasdaq = numbers["NYSE"], numbers["NASDAQ"]
    assert (nyse["advancing"], nyse["declining"], nyse["net"]) == (1653, 1007, 646)
    assert (nasdaq["advancing"], nasdaq["declining"], nasdaq["net"]) == (2886, 1958, 928)
    assert (round(nyse["volume_ratio"], 2), round(nasdaq["volume_ratio"], 2)) == (1.86, 1.79)
    assert (nyse["new_highs"], nyse["new_lows"], nasdaq["new_highs"], nasdaq["new_lows"]) == (19, 85, 23, 173)
    percents = ["pct_above_vwap", "pct_above_avg_50", "pct_above_avg_200"]
    assert [round(nyse[p]) for p in percents] == [61, 34, 28]
    assert [round(nasdaq[p]) for p in percents] == [59, 30, 23]


def test_internals_chart(conn):
    chart = client.get("/api/internals", params={"day": DAY}).json()["chart"]
    assert [p["net"] for p in chart["NYSE"]] == [813, 93, 50, 152, 240, 369, 522, 600, 744, 623, 567, 562, 639]
    assert (chart["NYSE"][0]["time"], chart["NYSE"][-1]["time"]) == ("10:00", "16:00")
    assert len(chart["NASDAQ"]) == 13


# a Saturday has no numbers, and that isn't an error
def test_internals_closed_day(conn):
    result = client.get("/api/internals", params={"day": "2026-12-26"}).json()
    assert result["numbers"] == {"NYSE": {}, "NASDAQ": {}}
    assert result["chart"] == {"NYSE": [], "NASDAQ": []}


# later rows win, and the ratio turns negative when more volume is in falling stocks
def test_internals_newest_row_wins():
    first = [("NYSE", "advancing", 900.0), ("NYSE", "declining", 100.0), ("NYSE", "up_volume", 50.0), ("NYSE", "down_volume", 10.0)]
    last = [("NYSE", "advancing", 300.0), ("NYSE", "declining", 700.0), ("NYSE", "up_volume", 10.0), ("NYSE", "down_volume", 40.0)]
    nyse = api.latest_internals(FakeConn(first + last), date(2026, 12, 23))["NYSE"]
    assert (nyse["net"], nyse["volume_ratio"]) == (-400, -4)


# ---------- sectors ----------

# best to worst
def test_sectors(conn):
    rows = client.get("/api/sectors", params={"day": DAY}).json()["sectors"]
    assert list(rounded(rows).items()) == [("XLI", 1.28), ("XLK", 1.26), ("XLRE", 0.90), ("XLB", 0.86), ("XLV", 0.68), ("XLU", 0.60),
                                           ("XLF", 0.49), ("XLP", 0.47), ("XLC", 0.34), ("XLY", 0.26), ("XLE", 0.15)]
    assert rows[0]["name"] == "Industrials"


# ---------- status ----------

def test_status(conn):
    result = client.get("/api/status").json()
    assert result["open"] in (True, False)
    age = datetime.now(timezone.utc) - datetime.fromisoformat(result["updated_at"])
    assert timedelta(0) <= age < timedelta(days=7)


# ---------- saving the ticker list ----------

# repeats and spaces are cleaned up, and the page gets the new list back in the same order
def test_save_tickers(conn):
    assert client.put("/api/tickers", json=["VIX", "kre ", "SPY", "VIX"]).json() == {"tickers": ["VIX", "KRE", "SPY"]}
    rows = client.get("/api/prices", params={"day": DAY}).json()["tickers"]
    assert [row["symbol"] for row in rows] == ["VIX", "KRE", "SPY"]
    assert rows[0]["as_of"] == DAY


# a refused list changes nothing
def test_save_tickers_refuses_unknown_symbol(conn):
    before = conn.execute("SELECT symbol, position FROM homepage_tickers ORDER BY position").fetchall()
    answer = client.put("/api/tickers", json=["SPY", "XYZQQ"])
    assert (answer.status_code, answer.json()["detail"]) == (400, "No prices for XYZQQ")
    assert conn.execute("SELECT symbol, position FROM homepage_tickers ORDER BY position").fetchall() == before


def test_save_tickers_refuses_more_than_12():
    assert client.put("/api/tickers", json=[f"A{n}" for n in range(13)]).status_code == 400
