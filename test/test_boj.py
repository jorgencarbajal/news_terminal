from datetime import datetime, timezone
from pathlib import Path

from news_terminal.sources import boj

FIXTURES = Path(__file__).parent / "fixtures"


# the saved English feed (Dec 18), parsed: only the monetary policy items
def load_feed():
    return boj.parse_feed((FIXTURES / "boj_feed.xml").read_bytes())


# the saved 2026 speeches table (Dec 18), parsed
def load_speeches():
    return boj.parse_speeches((FIXTURES / "boj_speeches.htm").read_bytes())


# find one parsed item by its ID
def item_by_id(items, item_id):
    return next(i for i in items if i["id"] == item_id)


# 5 of the feed's 45 items are under /en/mopo/; links become https, the ID is the file name and pubDate keeps its time
def test_parse_feed():
    items = load_feed()
    assert [i["id"] for i in items] == ["k261218a", "mpr261218a", "k261218b", "hanki26b", "mpr261130a"]
    first = items[0]
    assert first["link"] == "https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261218a.pdf"
    assert first["title"] == "Change in the Guideline for Money Market Operations"
    assert first["author"] == ""
    assert first["published_at"] == datetime(2026, 12, 18, 3, 40, tzinfo=timezone.utc)


# the table gives 25 speeches (header row skipped), with speaker and date at midnight Tokyo time
def test_parse_speeches():
    items = load_speeches()
    assert len(items) == 25
    first = items[0]
    assert first["id"] == "ko261130a"
    assert first["link"] == "https://www.boj.or.jp/en/about/press/koen_2026/ko261130a.htm"
    assert first["author"] == "UEDA Kazuo, Governor"
    assert first["title"].startswith('"Japan\'s Economy and Monetary Policy"')
    assert first["published_at"] == datetime(2026, 11, 29, 15, 0, tzinfo=timezone.utc)


# month spellings like "Sept." and "June" and a one-digit day with extra spaces ("Feb.  6") all parse
def test_parse_speeches_dates():
    months = {i["published_at"].month for i in load_speeches()}
    assert {2, 6, 9}.issubset(months)
    assert item_by_id(load_speeches(), "ko260206a")["published_at"].day == 6


# an empty page (next year's table before its first speech) gives no items
def test_parse_speeches_empty():
    assert boj.parse_speeches(b"") == []


# a year whose table doesn't exist yet (404) returns b"" instead of failing
def test_fetch_speeches_404(monkeypatch):
    class Missing:
        status_code = 404
    monkeypatch.setattr(boj.requests, "get", lambda *args, **kwargs: Missing())
    assert boj.fetch_speeches(2027) == b""


# an item already saved is read from disk, never downloaded again; the file name is the link's last part
def test_fetch_item_reads_saved_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(boj, "BOJ_DIR", tmp_path)
    saved = tmp_path / "items" / "k261218a.pdf"
    saved.parent.mkdir()
    saved.write_bytes(b"saved copy")
    assert boj.fetch_item(load_feed()[0]) == b"saved copy"


# the speech page: speaker line first, full text through the closing line
def test_parse_item_speech():
    body = boj.parse_item((FIXTURES / "boj_speech.htm").read_bytes())
    assert body.startswith("UEDA Kazuo")
    assert "Introduction" in body
    assert body.endswith("Thank you very much for your attention.")


# the decision PDF: pypdf reads the vote and the new rate
def test_parse_item_pdf():
    body = boj.parse_item((FIXTURES / "boj_decision.pdf").read_bytes())
    assert "Change in the Guideline for Money Market Operations" in body
    assert "7-2 majority vote" in body
    assert "around 1.5" in body


# a page without main div.outline gives an empty body
def test_parse_item_missing_outline():
    assert boj.parse_item(b"<html><body><main><p>no outline</p></main></body></html>") == ""


# the decision and its (Reference) note get boj:monetary_policy; other mpmdeci files don't; the Diet report is boj:diet
def test_to_record_feed_kinds():
    items = load_feed()
    decision = boj.to_record(item_by_id(items, "k261218a"), "text")
    assert decision.source == "boj"
    assert decision.source_id == "k261218a"
    assert decision.tags == ["boj", "boj:mpmdeci", "boj:monetary_policy"]
    assert decision.author == ""
    assert decision.body == "text"
    assert boj.to_record(item_by_id(items, "k261218b"), "").tags == ["boj", "boj:mpmdeci", "boj:monetary_policy"]
    assert boj.to_record(item_by_id(items, "mpr261218a"), "").tags == ["boj", "boj:mpmdeci"]
    assert boj.to_record(item_by_id(items, "hanki26b"), "").tags == ["boj", "boj:diet"]


# a speech: tagged boj:speech, author from the table's Speaker column
def test_to_record_speech():
    record = boj.to_record(load_speeches()[0], "")
    assert record.tags == ["boj", "boj:speech"]
    assert record.author == "UEDA Kazuo, Governor"
