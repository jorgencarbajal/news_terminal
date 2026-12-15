from datetime import timezone
from pathlib import Path

from news_terminal.sources import fed

FIXTURES = Path(__file__).parent / "fixtures"


# the feed parses into 20 items with UTC dates
def test_parse_feed():
    items = fed.parse_feed((FIXTURES / "press_all.xml").read_bytes())
    assert len(items) == 20
    assert items[0]["guid"].startswith("https://www.federalreserve.gov/")
    assert items[0]["published_at"].tzinfo == timezone.utc


# a speech page gives its full text, starting at the first paragraph
def test_parse_page_speech():
    body = fed.parse_page((FIXTURES / "cook20261211a.htm").read_bytes())
    assert body.startswith("Thank you, Yelena")
    assert len(body) > 10000


# FOMC minutes (a different layout) give the whole document
def test_parse_page_minutes():
    body = fed.parse_page((FIXTURES / "fomcminutes20261028.htm").read_bytes())
    assert "A joint meeting of the Federal Open Market Committee" in body
    assert "Committee Policy Actions" in body
    assert len(body) > 30000


# an implementation note (third layout) is parsed too
def test_parse_page_implementation_note():
    body = fed.parse_page((FIXTURES / "monetary20261209a1.htm").read_bytes())
    assert "interest rate paid on reserve balances" in body


# a page with none of the known layouts returns an empty body
def test_parse_page_unknown_layout():
    html = b"<html><body><p>Some other page</p></body></html>"
    assert fed.parse_page(html) == ""


# a statement page links to its minutes; a speech links to nothing
def test_linked_pages():
    html = (FIXTURES / "monetary20261118a.htm").read_bytes()
    assert fed.linked_pages(html) == [
        "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261028.htm"
    ]
    assert fed.linked_pages((FIXTURES / "cook20261211a.htm").read_bytes()) == []


# a speech becomes a Record with the speaker as author and the right tags
def test_to_record_speech():
    item = {
        "guid": "https://www.federalreserve.gov/newsevents/speech/cook20261211a.htm",
        "link": "https://www.federalreserve.gov/newsevents/speech/cook20261211a.htm",
        "title": "Cook, Continuous Improvement in Financial Stability Analysis",
        "description": "Speech At the New York Association for Business Economics, New York, New York",
        "category": "Speech",
        "published_at": None,
    }
    record = fed.to_record(item, "body text")
    assert record.author == "Cook"
    assert record.tags == ["fed", "fed:speech"]
    assert record.summary == item["description"]
    assert len(record.text_hash) == 64
    assert fed.to_record(item, "body text", "minutes").tags == ["fed", "fed:minutes"]