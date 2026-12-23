import gzip
from datetime import date
from pathlib import Path

import pytest

from news_terminal.sources import fred

FIXTURES = Path(__file__).parent / "fixtures"


# the saved PAYEMS and high-yield spread replies (5-year window asked on Dec 18), parsed
def load(name):
    return fred.parse_observations((FIXTURES / name).read_bytes())


# a stand-in for requests' reply: just a status code and the bytes
class FakeResponse:
    def __init__(self, status_code, content):
        self.status_code = status_code
        self.content = content


# replace requests.get with one that always answers with the given reply, and set a fake key
@pytest.fixture
def fake_get(monkeypatch):
    def install(status_code, content):
        monkeypatch.setenv("FRED_API_KEY", "secret123")
        monkeypatch.setattr(fred.requests, "get", lambda *args, **kwargs: FakeResponse(status_code, content))
    return install


# 52 series, no repeats, and every LATEST_ONLY name is one of them
def test_series():
    assert len(fred.SERIES) == 52
    assert len(set(fred.SERIES)) == 52
    assert fred.LATEST_ONLY <= set(fred.SERIES)


# August 2026 payrolls: first print and two revisions, each its own row dated by its release
def test_parse_revisions():
    august = [r for r in load("fred_payems.json") if r[0] == date(2026, 8, 1)]
    assert august == [(date(2026, 8, 1), 159075.0, date(2026, 9, 4)),
                      (date(2026, 8, 1), 159015.0, date(2026, 10, 2)),
                      (date(2026, 8, 1), 159068.0, date(2026, 11, 6))]


# no number came out before its own date, so none was stamped with the window's start date
def test_parse_vintages_real():
    for name in ["fred_payems.json", "fred_hy.json"]:
        rows = load(name)
        assert all(vintage >= obs_date for obs_date, value, vintage in rows)
        assert not any(vintage == date(2021, 12, 19) for obs_date, value, vintage in rows)


# holidays come as "." and become None; the newest spread is 3.71 on Dec 17
def test_parse_missing_and_latest():
    rows = load("fred_hy.json")
    assert sum(value is None for obs_date, value, vintage in rows) == 8
    assert (date(2023, 12, 25), None, date(2023, 12, 26)) in rows
    assert rows[-1] == (date(2026, 12, 17), 3.71, date(2026, 12, 17))


# existing home sales (asked on Dec 23): 14 months, the first one blank, and every vintage is the day we asked
def test_parse_latest_only():
    rows = load("fred_existing_homes.json")
    assert len(rows) == 14
    assert rows[0] == (date(2025, 10, 1), None, date(2026, 12, 23))
    assert rows[-1] == (date(2026, 11, 1), 3490000.0, date(2026, 12, 23))
    assert {vintage for obs_date, value, vintage in rows} == {date(2026, 12, 23)}


# fetch_observations asks for the last 5 years, with the vintage window starting the same day
def test_fetch_observations_params(monkeypatch):
    calls = []
    monkeypatch.setattr(fred, "fetch", lambda endpoint, params, folder: calls.append((endpoint, params, folder)) or b"")
    fred.fetch_observations("PAYEMS", date(2026, 12, 18))
    endpoint, params, folder = calls[0]
    assert endpoint == "series/observations"
    assert params == {"series_id": "PAYEMS", "observation_start": "2021-12-19", "realtime_start": "2021-12-19",
                      "realtime_end": "9999-12-31"}
    assert folder == fred.FRED_DIR / "PAYEMS"


# LATEST_ONLY series are asked for without the realtime settings, so FRED sends only today's numbers
def test_fetch_observations_latest_only(monkeypatch):
    calls = []
    monkeypatch.setattr(fred, "fetch", lambda endpoint, params, folder: calls.append(params) or b"")
    for series in sorted(fred.LATEST_ONLY):
        fred.fetch_observations(series, date(2026, 12, 18))
    assert calls == [{"series_id": s, "observation_start": "2021-12-19"} for s in sorted(fred.LATEST_ONLY)]


# a raw copy is saved gzipped the first time, not again for the same answer, and again when it changes
def test_fetch_saves_only_when_changed(fake_get, tmp_path):
    fake_get(200, b'{"a": 1}')
    assert fred.fetch("series/observations", {"series_id": "X"}, tmp_path) == b'{"a": 1}'
    fred.fetch("series/observations", {"series_id": "X"}, tmp_path)
    saved = sorted(tmp_path.glob("*.json.gz"))
    assert len(saved) == 1
    assert gzip.decompress(saved[0].read_bytes()) == b'{"a": 1}'
    saved[0].rename(tmp_path / "20000101T000000Z.json.gz")    # copies are named by the second; make room for the next one
    fake_get(200, b'{"a": 2}')
    fred.fetch("series/observations", {"series_id": "X"}, tmp_path)
    assert len(list(tmp_path.glob("*.json.gz"))) == 2


# a failed request raises an error naming the endpoint, series and status, never the key; nothing is saved
def test_fetch_error_hides_key(fake_get, tmp_path):
    fake_get(400, b'{"error_message": "Bad Request"}')
    with pytest.raises(RuntimeError) as err:
        fred.fetch("series/observations", {"series_id": "NAPM"}, tmp_path)
    assert str(err.value) == "FRED series/observations NAPM answered 400"
    assert "secret123" not in str(err.value)
    assert not list(tmp_path.glob("*"))
