import gzip
from datetime import datetime, timezone
from pathlib import Path

from news_terminal.sources import boe

FIXTURES = Path(__file__).parent / "fixtures"


# one saved BoE feed (Dec 18), parsed
def load_items(name):
    return boe.parse_feed((FIXTURES / f"boe_{name}.xml").read_bytes())


# find one parsed item in a feed by the start of its title
def item_by_title(name, start):
    return next(i for i in load_items(name) if i["title"].startswith(start))


# the speeches feed parses into 50 items; the guid loses its braces, the description is kept and pubDate is UTC
def test_parse_feed():
    items = load_items("speeches")
    assert len(items) == 50
    first = items[0]
    assert first["id"] == "6DCE80DD-8666-4400-BE39-427E39D7E0AB"
    assert first["title"] == "Five reasons for 50 \u2212 speech by Catherine L. Mann"
    assert first["description"].startswith("Given at the National Institute of Economic and Social Research")
    assert first["published_at"] == datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)


# news and speech items are always kept; from publications only the listed folders (here the Agents' summary and the FSR)
def test_keep():
    assert all(boe.keep(i, "news") for i in load_items("news"))
    kept = [i for i in load_items("publications") if boe.keep(i, "publications")]
    folders = sorted(i["link"].split("/")[3] for i in kept)
    assert folders == ["agents-summary", "financial-stability-report"]


# a page already saved is unpacked from its .html.gz file, never downloaded again
def test_fetch_page_reads_saved_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(boe, "BOE_DIR", tmp_path)
    item = load_items("speeches")[0]
    saved = tmp_path / "pages" / (item["id"] + ".html.gz")
    saved.parent.mkdir()
    saved.write_bytes(gzip.compress(b"saved copy"))
    assert boe.fetch_page(item) == b"saved copy"


# the decision page: summary and minutes kept once each, the banner ("Current Bank Rate"), related links and "Back to top" left out
def test_parse_page_decision():
    body = boe.parse_page((FIXTURES / "boe_decision.html").read_bytes())
    assert body.startswith("Monetary Policy Summary, December 2026")
    assert "Brian Bell was present as the Treasury representative." in body
    assert body.count("At its meeting ending on 16 December 2026") == 1
    assert "Current Bank Rate" not in body
    assert "Back to top" not in body
    assert "Monetary Policy Committee dates for 2027" not in body


# the interview transcript: the Q&A is kept, the related letter link is not
def test_parse_page_interview():
    body = boe.parse_page((FIXTURES / "boe_interview.html").read_bytes())
    assert body.startswith("Transcript")
    assert "Sky News:" in body
    assert "Exchange of letters" not in body
    assert "\n\n\n" not in body


# a page without content-block divs gives an empty body
def test_parse_page_empty():
    assert boe.parse_page(b"<html><body><main><p>no block</p></main></body></html>") == ""


# a speech: tagged boe:speech, author after "speech by", summary from the description
def test_to_record_speech():
    record = boe.to_record(load_items("speeches")[0], "text")
    assert record.source == "boe"
    assert record.source_id == "6DCE80DD-8666-4400-BE39-427E39D7E0AB"
    assert record.tags == ["boe", "boe:speech"]
    assert record.author == "Catherine L. Mann"
    assert record.summary.startswith("Given at")
    assert record.body == "text"


# "Remarks by" also gives the author; a title with no marker gives none
def test_to_record_author_variants():
    remarks = boe.to_record(item_by_title("speeches", "Homophones"), "")
    assert remarks.author == "Huw Pill"
    slides = boe.to_record(item_by_title("speeches", "Slides from"), "")
    assert slides.author == ""


# the rate decision: kind from the link folder plus boe:monetary_policy, no author
def test_to_record_decision():
    record = boe.to_record(item_by_title("news", "Bank Rate maintained at 4%"), "")
    assert record.tags == ["boe", "boe:monetary_policy_summary_and_minutes", "boe:monetary_policy"]
    assert record.author == ""


# other kinds come straight from the link folder (news, letter, agents_summary)
def test_to_record_other_kinds():
    news = boe.to_record(item_by_title("news", "Transcript of the Governor"), "")
    assert news.tags == ["boe", "boe:news"]
    letter = boe.to_record(item_by_title("news", "Exchange of letters"), "")
    assert letter.tags == ["boe", "boe:letter"]
    agents = boe.to_record(item_by_title("publications", "Agents' summary"), "")
    assert agents.tags == ["boe", "boe:agents_summary"]
