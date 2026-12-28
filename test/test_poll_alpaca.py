from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from news_terminal import internals
from news_terminal.sources import alpaca
from news_terminal.store import db

NY = ZoneInfo("America/New_York")
SCRIPT = Path(__file__).parent.parent / "scripts" / "poll_alpaca.py"


# a stand-in for the database: no day is finished yet
class FakeConn:
    def execute(self, sql, params=None):
        return self

    def fetchone(self):
        return None

    def commit(self):
        pass

    def close(self):
        pass


# runs the whole script at a pretend time, with nothing downloaded or saved, and returns the list of what it did
@pytest.fixture
def run(monkeypatch):
    def start(now, failing=None):
        steps = []

        def fetch_bars(symbols, timeframe, start, end):
            steps.append(("fetch", timeframe, start, end))
            if timeframe == failing:
                raise RuntimeError("Alpaca answered 500")
            return b'{"bars":{},"next_page_token":null}'

        monkeypatch.setattr(db, "connect", FakeConn)
        monkeypatch.setattr(db, "insert_prices", lambda *args: 0)
        monkeypatch.setattr(db, "insert_corporate_actions", lambda conn, actions, source, version: steps.append(("actions", [a["symbol"] for a in actions])) or 0)
        monkeypatch.setattr(db, "insert_internals", lambda conn, rows, timeframe, measured_at, version: steps.append(("internals", timeframe, measured_at)) or 1)
        monkeypatch.setattr(alpaca, "fetch_exchanges", lambda today: {"SPY": "ARCA"})
        monkeypatch.setattr(alpaca, "fetch_bars", fetch_bars)
        monkeypatch.setattr(alpaca, "fetch_actions", lambda start, end: b"")
        monkeypatch.setattr(alpaca, "parse_actions", lambda data: [{"symbol": "SOON", "ex_date": date(2026, 12, 25), "process_date": date(2027, 1, 29)},
                                                                   {"symbol": "LATER", "ex_date": date(2027, 1, 15), "process_date": date(2027, 1, 15)}])
        monkeypatch.setattr(internals, "split_factors", lambda conn: {})
        monkeypatch.setattr(internals, "load_daily", lambda conn, start, end, factors: pd.DataFrame(columns=["symbol", "day", "high", "low", "close", "vwap", "volume"]))
        monkeypatch.setattr(internals, "levels", lambda daily, day: None)
        monkeypatch.setattr(internals, "load_today", lambda conn, start, end: pd.DataFrame({"close": [1.0]} if end > start else {}))
        monkeypatch.setattr(internals, "breadth", lambda now, table, exchanges: [])
        exec(SCRIPT.read_text(encoding="utf-8").replace("datetime.now(NY)", "NOW"), {"NOW": now, "__name__": "poll_alpaca"})
        return steps
    return start


def ny(*parts):
    return datetime(*parts, tzinfo=NY)


# 11:17: the last two finished bars, then the internals at 10:30 and 11:00
def test_daytime(run):
    assert run(ny(2026, 12, 22, 11, 17)) == [
        ("fetch", "30Min", ny(2026, 12, 22, 10, 0), ny(2026, 12, 22, 10, 59, 59)),
        ("internals", "30min", ny(2026, 12, 22, 10, 30)),
        ("internals", "30min", ny(2026, 12, 22, 11, 0)),
    ]


# 10:17: the first bar of the day, never anything before 9:30
def test_first_run_of_the_day(run):
    assert run(ny(2026, 12, 22, 10, 17)) == [
        ("fetch", "30Min", ny(2026, 12, 22, 9, 30), ny(2026, 12, 22, 9, 59, 59)),
        ("internals", "30min", ny(2026, 12, 22, 10, 0)),
    ]


# no bars, no internals
def test_daytime_failed_download(run):
    assert [step[0] for step in run(ny(2026, 12, 22, 11, 17), failing="30Min")] == ["fetch"]


# evening: 30-minute bars, then daily bars, then 13 half hours of internals, for each weekday of the last 6 days; actions up to 4 days ahead
def test_evening(run):
    steps = run(ny(2026, 12, 22, 20, 20))
    days = [17, 18, 21, 22]    # December 19 and 20 are a weekend
    assert [(step[1], step[2].day) for step in steps if step[0] == "fetch"] == [(timeframe, day) for day in days for timeframe in ["30Min", "1Day"]]
    assert [step[0] for step in steps[:15]] == ["fetch", "fetch"] + ["internals"] * 13
    assert steps[2][2] == ny(2026, 12, 17, 10, 0) and steps[14][2] == ny(2026, 12, 17, 16, 0)
    assert steps[-1] == ("actions", ["SOON"])


# a day whose 30-minute bars failed must not get its daily bars, or it would count as finished
def test_evening_failed_download(run):
    steps = run(ny(2026, 12, 22, 20, 20), failing="30Min")
    assert {step[1] for step in steps if step[0] == "fetch"} == {"30Min"}
    assert not [step for step in steps if step[0] == "internals"]
