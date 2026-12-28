import gzip
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from news_terminal.sources import alpaca

FIXTURES = Path(__file__).parent / "fixtures"
START = datetime(2026, 12, 21, 14, 30, tzinfo=timezone.utc)
END = datetime(2026, 12, 21, 15, 29, 59, tzinfo=timezone.utc)


# a stand-in for requests' reply: just a status code and the bytes
class FakeResponse:
    def __init__(self, status_code, content):
        self.status_code = status_code
        self.content = content


# save raw files in a temporary folder instead of data/raw/alpaca
@pytest.fixture
def raw_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(alpaca, "ALPACA_DIR", tmp_path)
    return tmp_path


# replace fetch_page with one that hands out the given pages in order and writes down the params of each request
@pytest.fixture
def fake_pages(monkeypatch):
    def install(pages):
        calls, left = [], list(pages)
        monkeypatch.setattr(alpaca, "fetch_page", lambda url, params: calls.append((url, dict(params))) or left.pop(0))
        return calls
    return install


# two saved pages (AAPL and KO, then TLT) become one row per bar, in the order insert_prices expects
def test_parse_bars():
    rows = alpaca.parse_bars((FIXTURES / "alpaca_bars.jsonl").read_bytes())
    assert [r[0] for r in rows] == ["AAPL", "AAPL", "KO", "KO", "TLT", "TLT"]
    assert rows[0] == ("AAPL", START, 336.195, 341.44, 336, 339.89, 4849914, 91449, 339.317154)


# a holiday comes back with no bars
def test_parse_bars_empty():
    assert alpaca.parse_bars(b'{"bars":{},"next_page_token":null}') == []


# each kind of event keeps its symbol under a different name; mergers and name changes have no ex-date
def test_parse_actions():
    actions = alpaca.parse_actions((FIXTURES / "alpaca_actions.jsonl").read_bytes())
    assert [(a["action_type"], a["symbol"], a["process_date"], a["ex_date"]) for a in actions] == [
        ("forward_splits", "GLTR", date(2026, 12, 21), date(2026, 12, 21)),
        ("cash_dividends", "SPY", date(2027, 1, 29), date(2026, 12, 18)),
        ("stock_mergers", "ARWYF", date(2026, 12, 22), None),
        ("name_changes", "BCCQ", date(2026, 12, 24), None),
        ("spin_offs", "BMGL", date(2026, 12, 21), date(2026, 12, 21)),
    ]
    assert actions[0]["source_id"] == "bde57e18-9aaf-41bb-8c02-cda7f28a0033"
    assert actions[0]["raw"]["new_rate"] == 10


# OTC stocks are left out, and the second call the same day reads the saved list instead of downloading it again
def test_fetch_symbols(raw_dir, fake_pages):
    calls = fake_pages([b'[{"symbol": "KO", "exchange": "NYSE"}, {"symbol": "ARWYF", "exchange": "OTC"}, {"symbol": "AAPL", "exchange": "NASDAQ"}]'])
    assert alpaca.fetch_symbols(date(2026, 12, 21)) == ["AAPL", "KO"]
    assert alpaca.fetch_symbols(date(2026, 12, 21)) == ["AAPL", "KO"]
    assert alpaca.fetch_exchanges(date(2026, 12, 21)) == {"KO": "NYSE", "ARWYF": "OTC", "AAPL": "NASDAQ"}
    assert len(calls) == 1
    assert (raw_dir / "symbols" / "2026-12-21.json.gz").exists()


# 501 symbols go out as 500 and 1; the first group has a second page, asked for with the bookmark; everything is saved in one file
def test_fetch_bars(raw_dir, fake_pages):
    pages = [b'{"bars":{},"next_page_token":"abc"}', b'{"bars":{},"next_page_token":null}', b'{"bars":{},"next_page_token":null}']
    calls = fake_pages(pages)
    data = alpaca.fetch_bars([f"S{i}" for i in range(501)], "30Min", START, END)
    assert [len(params["symbols"].split(",")) for url, params in calls] == [500, 500, 1]
    assert [params.get("page_token") for url, params in calls] == [None, "abc", None]
    assert calls[0][1]["timeframe"] == "30Min"
    assert (calls[0][1]["start"], calls[0][1]["end"]) == ("2026-12-21T14:30:00+00:00", "2026-12-21T15:29:59+00:00")
    assert data == b"\n".join(pages)
    saved = list((raw_dir / "30Min").glob("*.json.gz"))
    assert len(saved) == 1
    assert gzip.decompress(saved[0].read_bytes()) == data


# corporate actions follow the bookmark too, and the dates go out as text
def test_fetch_actions(raw_dir, fake_pages):
    pages = [b'{"corporate_actions":{},"next_page_token":"abc"}', b'{"corporate_actions":{},"next_page_token":null}']
    calls = fake_pages(pages)
    data = alpaca.fetch_actions(date(2026, 12, 18), date(2027, 2, 23))
    assert (calls[0][1]["start"], calls[0][1]["end"]) == ("2026-12-18", "2027-02-23")
    assert [params.get("page_token") for url, params in calls] == [None, "abc"]
    saved = list((raw_dir / "actions").glob("*.json.gz"))
    assert len(saved) == 1
    assert gzip.decompress(saved[0].read_bytes()) == data


# a failed request raises an error with the status, never the keys
def test_fetch_page_error_hides_keys(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "key123")
    monkeypatch.setenv("ALPACA_API_SECRET", "secret123")
    monkeypatch.setattr(alpaca.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(alpaca.requests, "get", lambda *args, **kwargs: FakeResponse(403, b""))
    with pytest.raises(RuntimeError) as err:
        alpaca.fetch_page(alpaca.BARS_URL, {"symbols": "SPY"})
    assert "403" in str(err.value)
    assert "key123" not in str(err.value) and "secret123" not in str(err.value)
