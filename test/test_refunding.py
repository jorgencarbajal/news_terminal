from datetime import datetime, timezone
from pathlib import Path

from news_terminal.sources import refunding

FIXTURES = Path(__file__).parent / "fixtures"


# the saved list page (November 2026 refunding, saved Dec 19), parsed
def load_list():
    return refunding.parse_list((FIXTURES / "refunding_list.html").read_bytes())


# a saved press release page, parsed
def load_page(name):
    return refunding.parse_page((FIXTURES / name).read_bytes())


# a stand-in for requests' reply
class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass


# 16 links in three groups, each stamped with its group's release time in UTC
def test_parse_list():
    links = load_list()
    assert len(links) == 16
    assert links[0] == {"title": "Financing Estimates: 2026 - 4th Quarter",
                        "url": "https://home.treasury.gov/news/press-releases/sb0675",
                        "released_at": datetime(2026, 11, 2, 20, 0, tzinfo=timezone.utc)}
    assert links[-1]["url"].endswith("/2026-4th-Quarter.xls")
    assert links[-1]["released_at"] == datetime(2026, 10, 16, 16, 0, tzinfo=timezone.utc)


# the Wednesday 8:30 am New York group is 13:30 UTC; the invisible zero-width space is gone from the Economic Policy title
def test_parse_list_times_and_titles():
    links = {l["title"]: l for l in load_list()}
    assert links["Policy Statement: 2026 - 4th Quarter"]["released_at"] == datetime(2026, 11, 4, 13, 30, tzinfo=timezone.utc)
    assert "Economic Policy Statements to TBAC: 2026 - 4th Quarter" in links
    assert not any("\u200b" in title for title in links)


# 5 press releases (articles), 11 files (raw only)
def test_parse_list_press_releases():
    releases = [l for l in load_list() if "/news/press-releases/" in l["url"]]
    assert [l["url"].rsplit("/", 1)[1] for l in releases] == ["sb0675", "sb0676", "sb0678", "sb0679", "sb0680"]


# the estimates release: the borrowing number, and its table as one line per row
def test_parse_page_estimates():
    body = load_page("refunding_sb0675.html")
    assert "Treasury expects to borrow $618 billion" in body
    assert "Opening Balance | $919 | $919 | $0 | $950 | $984 | $34" in body.split("\n\n")


# the policy statement: starts with its first paragraph, auction sizes read row by row, table numbers not repeated
def test_parse_page_statement():
    body = load_page("refunding_sb0678.html")
    blocks = body.split("\n\n")
    assert blocks[0].startswith("WASHINGTON — The U.S. Department of the Treasury is offering $125 billion")
    assert "Nov-26 | 69 | 58 | 70 | 44 | 42 | 16 | 25 | 28" in blocks
    assert "69" not in blocks
    assert "The next quarterly refunding announcement will take place on Wednesday, February 3, 2027." in blocks


# a page without the body block gives an empty body
def test_parse_page_missing_body():
    assert refunding.parse_page(b"<html><body><p>nothing here</p></body></html>") == ""


# the record: source, ID from the link, release time, kind and quarter tags
def test_to_record():
    link = next(l for l in load_list() if l["url"].endswith("sb0678"))
    record = refunding.to_record(link, "text")
    assert (record.source, record.source_id, record.headline) == ("treasury_qr", "sb0678", "Policy Statement: 2026 - 4th Quarter")
    assert record.published_at == datetime(2026, 11, 4, 13, 30, tzinfo=timezone.utc)
    assert record.tags == ["treasury", "refunding", "qr:policy_statement", "qr:2026q4"]


# "Economic Policy Statements" isn't read as "Policy Statement"; an unknown title gets qr:other and no quarter tag
def test_to_record_kinds():
    links = {l["title"]: l for l in load_list()}
    econ = refunding.to_record(links["Economic Policy Statements to TBAC: 2026 - 4th Quarter"], "")
    assert econ.tags == ["treasury", "refunding", "qr:econ_policy", "qr:2026q4"]
    odd = refunding.to_record({"title": "Something New", "url": "https://home.treasury.gov/news/press-releases/sb0999",
                               "released_at": datetime(2027, 2, 3, 13, 30, tzinfo=timezone.utc)}, "")
    assert odd.tags == ["treasury", "refunding", "qr:other"]


# a press release is saved as <id>.html and a file under its own name; a saved document is read back, not downloaded again
def test_fetch_doc(tmp_path, monkeypatch):
    monkeypatch.setattr(refunding, "QR_DIR", tmp_path)
    calls = []
    monkeypatch.setattr(refunding.requests, "get", lambda url, **kwargs: calls.append(url) or FakeResponse(b"doc"))
    page = {"url": "https://home.treasury.gov/news/press-releases/sb0678"}
    xml = {"url": "https://home.treasury.gov/system/files/221/TentativeAuctionScheduleQ42026.xml"}
    assert refunding.fetch_doc(page) == b"doc"
    assert refunding.fetch_doc(xml) == b"doc"
    assert (tmp_path / "docs" / "sb0678.html").read_bytes() == b"doc"
    assert (tmp_path / "docs" / "TentativeAuctionScheduleQ42026.xml").exists()
    assert refunding.fetch_doc(page) == b"doc"
    assert len(calls) == 2
