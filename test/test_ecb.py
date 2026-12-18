from datetime import datetime, timezone
from pathlib import Path

from news_terminal.sources import ecb

FIXTURES = Path(__file__).parent / "fixtures"


# the saved ECB feed (Dec 18), parsed
def load_items():
    return ecb.parse_feed((FIXTURES / "ecb_feed.xml").read_bytes())


# find one parsed item by its page ID
def item_by_id(page_id):
    return next(i for i in load_items() if i["id"] == page_id)


# the feed parses into 15 items; the ID comes from the link, the stray // is fixed, the title is trimmed and pubDate keeps its time
def test_parse_feed():
    items = load_items()
    assert len(items) == 15
    first = items[0]
    assert first["id"] == "ecb.gc261218~2d21328f73"
    assert first["link"] == "https://www.ecb.europa.eu/press/govcdec/otherdec/2026/html/ecb.gc261218~2d21328f73.en.html"
    assert first["title"].startswith("Decisions taken by the Governing Council")
    assert first["published_at"] == datetime(2026, 12, 18, 14, 0, tzinfo=timezone.utc)


# a PDF item gets its ID the same way (cut before .en.)
def test_parse_feed_pdf_id():
    item = item_by_id("ecb.sp261204_1~02a5cfc894")
    assert item["link"].endswith(".en.pdf")


# a page already saved is read from disk, never downloaded again; the file name is the link's last part
def test_fetch_page_reads_saved_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(ecb, "ECB_DIR", tmp_path)
    item = item_by_id("ecb.sp261209~e64049f200")
    saved = tmp_path / "pages" / "ecb.sp261209~e64049f200.en.html"
    saved.parent.mkdir()
    saved.write_bytes(b"saved copy")
    assert ecb.fetch_page(item) == b"saved copy"


# the speech page: the opening h2 and the place/date line are kept, footnotes and the page footer are not
def test_parse_page_speech():
    body = ecb.parse_page((FIXTURES / "ecb_speech.html").read_bytes())
    assert body.startswith("Opening remarks by Frank Elderson")
    assert "Aosta, 9 December 2026" in body
    assert "Reproduction is permitted" not in body
    assert "\n\n\n" not in body


# the rate decision page: the decision sentence and the h2 subheads are kept
def test_parse_page_decision():
    body = ecb.parse_page((FIXTURES / "ecb_decision.html").read_bytes())
    assert body.startswith("17 December 2026")
    assert "raise the three key ECB interest rates by 25 basis points" in body
    assert "Key ECB interest rates" in body


# a PDF gives an empty body for now; a page without main div.section gives "" too
def test_parse_page_pdf_and_missing_section():
    assert ecb.parse_page(b"%PDF-1.7 some bytes") == ""
    assert ecb.parse_page(b"<html><body><p>no section</p></body></html>") == ""


# a speech: tagged ecb:speech, author is the name before the colon
def test_to_record_speech():
    record = ecb.to_record(item_by_id("ecb.sp261209~e64049f200"), "text")
    assert record.source == "ecb"
    assert record.source_id == "ecb.sp261209~e64049f200"
    assert record.tags == ["ecb", "ecb:speech"]
    assert record.author == "Frank Elderson"
    assert record.body == "text"


# the rate decision: a press release with the extra ecb:monetary_policy tag and no author
def test_to_record_decision():
    record = ecb.to_record(item_by_id("ecb.mp261217~97b834c192"), "")
    assert record.tags == ["ecb", "ecb:press_release", "ecb:monetary_policy"]
    assert record.author == ""
    assert record.headline == "Monetary policy decisions"


# the press conference: both speakers before the colon become the author
def test_to_record_press_conference():
    item = next(i for i in load_items() if "/press_conference/" in i["link"])
    record = ecb.to_record(item, "")
    assert record.tags == ["ecb", "ecb:press_conference"]
    assert record.author == "Christine Lagarde, Boris Vujčić"


# an interview and the other Governing Council decisions get their kind tags
def test_to_record_other_kinds():
    interview = ecb.to_record(item_by_id("ecb.in261208~e1478da05e"), "")
    assert interview.tags == ["ecb", "ecb:interview"]
    assert interview.author == "Philip R. Lane"
    other = ecb.to_record(item_by_id("ecb.gc261218~2d21328f73"), "")
    assert other.tags == ["ecb", "ecb:other_decisions"]
    assert other.author == ""
