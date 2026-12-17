import gzip
from datetime import date, datetime, timezone
from pathlib import Path

from news_terminal.sources import edgar as e

FIXTURES = Path(__file__).parent / "fixtures"


# the bytes of one saved fixture file
def read(name):
    return (FIXTURES / name).read_bytes()


# one saved header file, parsed
def header(name):
    return e.parse_header(read(name).decode("utf-8"))


# a stand-in for get that fails the test if anything tries to download
def no_network(*args, **kwargs):
    raise AssertionError("tried to download")


# the feed page keeps 99 of 100 entries (the 8-K12B is dropped), 5 of them amendments
def test_parse_feed_keeps_8k_and_8ka():
    items = e.parse_feed(read("edgar_feed.xml"))
    assert len(items) == 99
    assert {item["form"] for item in items} == {"8-K", "8-K/A"}
    assert sum(item["form"] == "8-K/A" for item in items) == 5


# each entry gets its accession number, CIK (no leading zeros) and index-page link
def test_parse_feed_fields():
    item = e.parse_feed(read("edgar_feed.xml"))[0]
    assert set(item) == {"accession", "cik", "form", "url"}
    assert item["url"].endswith(f"{item['accession']}-index.htm")
    assert f"/data/{item['cik']}/" in item["url"]
    assert not item["cik"].startswith("0")


# Veradigm's header: New York acceptance time converted to UTC, items, name, CIK and industry code
def test_parse_header_veradigm():
    h = header("edgar_veradigm.hdr.sgml")
    assert h["accepted_at"] == datetime(2026, 12, 16, 21, 56, 46, tzinfo=timezone.utc)
    assert h["form"] == "8-K"
    assert h["items"] == ["2.02", "9.01"]
    assert h["names"] == ["Veradigm Inc."]
    assert h["ciks"] == ["0001124804"]
    assert h["sics"] == ["7373"]


# a joint filing lists both filers, and old company names are not picked up
def test_parse_header_joint_filing():
    h = header("edgar_regency.hdr.sgml")
    assert h["names"] == ["REGENCY CENTERS CORP", "REGENCY CENTERS LP"]
    assert h["ciks"] == ["0000910606", "0001066247"]
    assert h["sics"] == ["6798", "6500"]
    assert "REGENCY REALTY CORP" not in h["names"]


# the index page gives the main 8-K and the EX-99.1 press release, nothing else
def test_parse_index():
    assert e.parse_index(read("edgar_veradigm_index.htm")) == ["mdrx-20261216.htm", "ex-991veradigmbusinessupda.htm"]


# the main 8-K's text starts at the form itself: the hidden XBRL data and page title are gone
def test_html_to_text_8k():
    text = e.html_to_text(read("edgar_veradigm_8k.htm"))
    assert text.startswith("UNITED STATES\nSECURITIES AND EXCHANGE COMMISSION")
    assert "mdrx-20261216" not in text.splitlines()[0]
    assert "Delaware 000-32085 36-4392754" in text
    assert "  " not in text and "\n\n" not in text


# the press release's text starts at the exhibit: SEC's <TYPE>/<SEQUENCE> lines are gone
def test_html_to_text_exhibit():
    text = e.html_to_text(read("edgar_veradigm_ex991.htm"))
    assert text.startswith("Exhibit 99.1\nVeradigm Files 2025 Form 10-K")
    assert "<" not in text
    assert "CHICAGO \u2013 December 16, 2026" in text


# Veradigm's record: headline from item names, tags, index-page url, no tickers (OTC, not in SEC's list)
def test_to_record_veradigm():
    tickers = {1045810: ["NVDA"]}
    r = e.to_record(header("edgar_veradigm.hdr.sgml"), "0001628280-26-079794", "body", tickers)
    assert r.source == "edgar_8k"
    assert r.source_id == "0001628280-26-079794"
    assert r.headline == "Veradigm Inc.: Results of Operations; Exhibits"
    assert r.tags == ["edgar", "8k:2.02", "8k:9.01", "sic:7373"]
    assert r.url == "https://www.sec.gov/Archives/edgar/data/1124804/000162828026079794/0001628280-26-079794-index.htm"
    assert r.published_at == datetime(2026, 12, 16, 21, 56, 46, tzinfo=timezone.utc)
    assert r.tickers == []


# an 8-K/A gets the amend tag, and the company's tickers
def test_to_record_amendment():
    tickers = {63754: ["MKC", "MKC-V"]}
    r = e.to_record(header("edgar_amend.hdr.sgml"), "0000063754-26-000360", "body", tickers)
    assert r.headline == "MCCORMICK & CO INC: Benefit Plan Trading Halt; Exhibits"
    assert "8k:amend" in r.tags
    assert r.tickers == ["MKC", "MKC-V"]


# a joint filing gets both industry codes and every filer's tickers
def test_to_record_joint_filing():
    tickers = {910606: ["REG", "REGCO"], 1066247: ["REGLP"]}
    r = e.to_record(header("edgar_regency.hdr.sgml"), "0001193125-26-499455", "body", tickers)
    assert r.headline.startswith("REGENCY CENTERS CORP: ")
    assert "sic:6798" in r.tags and "sic:6500" in r.tags
    assert r.tickers == ["REG", "REGCO", "REGLP"]
    assert "8k:amend" not in r.tags


# load_tickers reads today's saved ticker file (no download) and groups tickers by CIK
def test_load_tickers_uses_saved_file(tmp_path, monkeypatch):
    monkeypatch.setattr(e, "EDGAR_DIR", tmp_path)
    monkeypatch.setattr(e, "get", no_network)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    e.save_gz(tmp_path / "tickers" / f"{day}.json.gz", read("edgar_tickers.json"))

    tickers = e.load_tickers()
    assert tickers[1045810] == ["NVDA"]
    assert tickers[910606] == ["REG", "REGCO", "REGCP"]
    assert tickers[63754] == ["MKC", "MKC-V"]


# fetch_file downloads once and saves gzipped, then reads from disk without downloading
def test_fetch_file_downloads_once(tmp_path, monkeypatch):
    path = tmp_path / "doc.htm.gz"
    monkeypatch.setattr(e, "get", lambda url: b"<p>hello</p>")
    assert e.fetch_file("u", path) == b"<p>hello</p>"
    assert gzip.decompress(path.read_bytes()) == b"<p>hello</p>"

    monkeypatch.setattr(e, "get", no_network)
    assert e.fetch_file("u", path) == b"<p>hello</p>"


# fetch_feed saves a new copy only when the entries change, not when only the title time changes
def test_fetch_feed_saves_only_changes(tmp_path, monkeypatch):
    pages = [
        b"<feed><title>10:00:00</title><entry>A</entry></feed>",
        b"<feed><title>10:05:00</title><entry>A</entry></feed>",
        b"<feed><title>10:10:00</title><entry>B</entry><entry>A</entry></feed>",
    ]
    monkeypatch.setattr(e, "EDGAR_DIR", tmp_path)
    monkeypatch.setattr(e, "get", lambda url, params: pages.pop(0))

    # fetch_feed only asks for the time when it saves, so one time per expected save
    times = [datetime(2026, 12, 16, 15, m, tzinfo=timezone.utc) for m in (0, 10)]

    class FakeDatetime:
        @staticmethod
        def now(tz):
            return times.pop(0)

    monkeypatch.setattr(e, "datetime", FakeDatetime)

    for _ in range(3):
        e.fetch_feed(0)

    saved = sorted(p.name for p in (tmp_path / "feed").glob("*.gz"))
    assert saved == ["20261216T150000Z_0.xml.gz", "20261216T151000Z_0.xml.gz"]


# the daily list keeps only 8-K and 8-K/A, once per filing: 7 of 12 lines (Regency's joint filing counted once)
def test_parse_daily():
    filings = e.parse_daily(read("edgar_daily.idx"))
    assert len(filings) == 7
    assert filings["0001628280-26-079794"] == "1124804"
    assert filings["0001193125-26-499455"] == "910606"


# fetch_daily asks for the right quarter's file, saves it, and reads it from disk the second time
def test_fetch_daily_url_and_saved_file(tmp_path, monkeypatch):
    urls = []

    def fake_get(url):
        urls.append(url)
        return b"list"

    monkeypatch.setattr(e, "EDGAR_DIR", tmp_path)
    monkeypatch.setattr(e, "get", fake_get)
    assert e.fetch_daily(date(2026, 12, 16)) == b"list"
    assert e.fetch_daily(date(2026, 12, 16)) == b"list"
    assert urls == ["https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/form.20261216.idx"]
    assert (tmp_path / "daily" / "20261216.idx.gz").exists()
