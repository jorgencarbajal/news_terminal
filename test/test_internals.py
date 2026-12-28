from datetime import date

import pandas as pd
import pytest

from news_terminal import internals

EXCHANGES = {"AAA": "NYSE", "BBB": "NYSE", "CCC": "NYSE", "DDD": "NASDAQ", "EEE": "ARCA"}


# a stand-in for the database: hands out the given answers in order and writes down the values each query was given
class FakeConn:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.params = []

    def execute(self, sql, params=None):
        self.params.append(params)
        return self

    def fetchall(self):
        return self.answers.pop(0)


# one daily bar per given close, ending on the given day; high and low are 1 above and below the close
def bars(symbol, closes, last_day):
    days = [d.date() for d in pd.bdate_range(end=last_day, periods=len(closes))]
    return pd.DataFrame({"symbol": symbol, "day": days, "high": [c + 1 for c in closes], "low": [c - 1 for c in closes],
                         "close": closes, "vwap": closes, "volume": 100})


# splits are kept only when the price moved closer to the split than to "nothing happened"; small ones are always kept
def test_split_factors_keeps_real_splits():
    day = date(2026, 12, 21)
    jumps = [("GLTR", day, 0.1, 0.099), ("HON", day, 2.0, 1.036), ("AEON", day, 72.0, 26.96), ("CBSH", day, 0.9524, 1.01)]
    conn = FakeConn([], [(symbol, day, factor) for symbol, day, factor, jump in jumps], jumps)
    assert internals.split_factors(conn) == {"GLTR": {day: 0.1}, "AEON": {day: 72.0}, "CBSH": {day: 0.9524}}


# a split is looked up under the stock's newest name, but only through renames on or after the split
def test_split_factors_follows_renames():
    renames = [("OLD", "MID", date(2026, 3, 1)), ("MID", "NEW", date(2026, 6, 1)), ("USED", "GONE", date(2025, 1, 1))]
    splits = [("OLD", date(2026, 2, 1), 10.0), ("USED", date(2026, 2, 1), 5.0)]
    conn = FakeConn(renames, splits, [])
    internals.split_factors(conn)
    assert conn.params[2][0] == ["NEW", "USED"]


# prices before a split are multiplied by its factor, prices on and after it are not; two splits multiply together; volume stays
def test_load_daily_adjusts_for_splits():
    rows = [("X", date(2026, 1, 5), 104.0, 96.0, 100.0, 100.0, 10), ("X", date(2026, 2, 2), 52.0, 48.0, 50.0, 50.0, 20),
            ("X", date(2026, 3, 2), 26.0, 24.0, 25.0, 25.0, 40), ("Y", date(2026, 1, 5), 11.0, 9.0, 10.0, 10.0, 5)]
    factors = {"X": {date(2026, 2, 2): 0.5, date(2026, 3, 2): 0.5}}
    daily = internals.load_daily(FakeConn(rows), date(2026, 1, 1), date(2026, 4, 1), factors)
    assert list(daily["close"]) == [25.0, 25.0, 25.0, 10.0]
    assert list(daily["high"]) == [26.0, 26.0, 26.0, 11.0]
    assert list(daily["vwap"]) == [25.0, 25.0, 25.0, 10.0]
    assert list(daily["volume"]) == [10, 20, 40, 5]


# levels use only the year before the day: not the day itself, and not older bars
def test_levels_window():
    old = pd.DataFrame({"symbol": "X", "day": [date(2025, 1, 2)], "high": [999.0], "low": [0.1], "close": [500.0], "vwap": [500.0], "volume": [1]})
    daily = pd.concat([old, bars("X", [10.0, 30.0, 20.0, 80.0], date(2026, 12, 24))])
    row = internals.levels(daily, date(2026, 12, 24)).loc["X"]
    assert (row["prev_close"], row["high_52w"], row["low_52w"], row["days"]) == (20.0, 31.0, 9.0, 3)


# the 50-day average covers the last 50 closes; a stock with fewer days gets a blank
def test_levels_averages():
    daily = pd.concat([bars("LONG", [1000.0] * 10 + [10.0] * 25 + [20.0] * 25, date(2026, 12, 23)), bars("NEW", [5.0] * 49, date(2026, 12, 23))])
    table = internals.levels(daily, date(2026, 12, 24))
    assert table.loc["LONG", "avg_50"] == pytest.approx(15.0)
    assert pd.isna(table.loc["LONG", "avg_200"])
    assert pd.isna(table.loc["NEW", "avg_50"])


# each exchange is counted by itself; unchanged stocks and other exchanges aren't counted; young stocks don't count as new highs or lows
def test_breadth():
    now = pd.DataFrame({"symbol": ["AAA", "BBB", "CCC", "DDD", "EEE"], "high": [12.0, 10.0, 10.0, 50.0, 99.0], "low": [10.0, 7.0, 10.0, 40.0, 90.0],
                        "close": [11.0, 8.0, 10.0, 45.0, 95.0], "vwap": [10.5, 9.0, 10.0, 44.0, 91.0], "volume": [300, 100, 50, 70, 1000]}).set_index("symbol")
    table = pd.DataFrame({"symbol": ["AAA", "BBB", "CCC", "DDD", "EEE"], "prev_close": [10.0, 9.0, 10.0, 40.0, 90.0], "high_52w": [11.5, 20.0, 20.0, 46.0, 91.0],
                          "low_52w": [5.0, 7.5, 5.0, 30.0, 50.0], "days": [250, 240, 250, 100, 250], "avg_50": [10.0, 9.0, None, 44.0, 1.0],
                          "avg_200": [12.0, 7.0, 9.0, 41.0, 1.0]}).set_index("symbol")
    values = {(exchange, measure): value for exchange, measure, value in internals.breadth(now, table, EXCHANGES)}
    nyse = {measure: value for (exchange, measure), value in values.items() if exchange == "NYSE"}
    assert nyse == {"advancing": 1, "declining": 1, "up_volume": 300, "down_volume": 100, "new_highs": 1, "new_lows": 1,
                    "pct_above_vwap": pytest.approx(100 / 3), "pct_above_avg_50": 50, "pct_above_avg_200": pytest.approx(200 / 3)}
    assert values["NASDAQ", "advancing"] == 1
    assert values["NASDAQ", "new_highs"] == 0
    assert {exchange for exchange, measure in values} == {"NYSE", "NASDAQ"}
