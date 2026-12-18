from datetime import datetime, timezone
from pathlib import Path

from news_terminal.sources import ustr

FIXTURES = Path(__file__).parent / "fixtures"

# a tiny item: the title and date spans above the body, a body paragraph, a list item, an image-only paragraph and ###
ITEM_HTML = """
<span id="pageTitle">Some Title</span>
<span><time datetime="2026-12-16T17:02:05-05:00">Wed, 12/16/2026 - 17:02</time></span>
<p>Outside the body.</p>
<div class="clearfix text-formatted field field--name-body field__item">
  <p><strong>WASHINGTON</strong> - Real text.</p>
  <ul><li>Point one</li></ul>
  <p><img src="x.png"></p>
  <p class="text-align-center">###</p>
</div>
"""


# the saved USTR feed (Dec 17), parsed
def load_items():
    return ustr.parse_feed((FIXTURES / "ustr_feed.xml").read_bytes())


# the feed parses into 10 items; the ID comes from the guid and pubDate becomes a UTC datetime
def test_parse_feed():
    items = load_items()
    assert len(items) == 10
    first = items[1]
    assert first["id"] == "14497"
    assert first["link"].startswith("https://ustr.gov/about/policy-offices/press-office/press-releases/2026/")
    assert first["title"].startswith("President Trump Delivers Lasting Wins")
    assert first["creator"] == "pbrouillette"
    assert first["html"] != ""
    assert first["published_at"] == datetime(2026, 12, 17, 0, 11, 44, tzinfo=timezone.utc)


# every item has its own ID, including the old 2009 item stuck at the top of the feed
def test_ids_unique():
    items = load_items()
    assert items[0]["id"] == "250"
    assert len({i["id"] for i in items}) == 10


# only the body div is kept: no title, date or text outside it, no empty paragraph, no ###
def test_html_to_text_keeps_body_only():
    assert ustr.html_to_text(ITEM_HTML) == "WASHINGTON - Real text.\n\nPoint one"


# HTML without the body div falls back to the whole HTML instead of crashing
def test_html_to_text_without_body_div():
    assert ustr.html_to_text("<p>Only text.</p>") == "Only text."


# a press release becomes a Record with the site ID, the creator and the kind tag from its link
def test_to_record_press_release():
    item = next(i for i in load_items() if i["id"] == "14496")
    record = ustr.to_record(item)
    assert record.source == "ustr"
    assert record.source_id == "14496"
    assert record.url == item["link"]
    assert record.headline.startswith("Ambassador Greer Issues a Statement on Framework")
    assert record.author == "pbrouillette"
    assert record.tags == ["ustr", "trade", "ustr:press_releases"]
    assert record.body.startswith("WASHINGTON – Today, Ambassador Jamieson Greer issued a statement")
    assert record.collected_at.tzinfo == timezone.utc


# the kind tag follows the link: fact sheets and the old blog item
def test_to_record_kind_tags():
    tags = {i["id"]: ustr.to_record(i).tags[-1] for i in load_items()}
    assert tags["14495"] == "ustr:fact_sheets"
    assert tags["250"] == "ustr:blog"


# a link outside the press office gets no kind tag
def test_to_record_no_kind_tag():
    item = load_items()[1] | {"link": "https://ustr.gov/trade-agreements/some-page"}
    assert ustr.to_record(item).tags == ["ustr", "trade"]


# every body in the feed is filled and has no HTML tags left
def test_every_body_clean():
    for item in load_items():
        body = ustr.to_record(item).body
        assert body != ""
        assert "<" not in body and "###" not in body
