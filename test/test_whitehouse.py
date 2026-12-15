from datetime import timezone
from pathlib import Path

from news_terminal.sources import whitehouse as wh

FIXTURES = Path(__file__).parent / "fixtures"

# a tiny item body: the site menu block, one real paragraph, a list, and the WordPress footer
MENU_HTML = """
<div class="wp-block-whitehouse-topper">
  <h1>Presidential Actions</h1>
  <ul><li>All</li><li>Executive Orders</li></ul>
</div>
<p>Real text.</p>
<ul><li>Point one</li></ul>
<p>The post <a href="https://www.whitehouse.gov/x/">X</a> appeared first on The White House.</p>
"""


# the saved White House News feed, parsed
def load_items():
    return wh.parse_feed((FIXTURES / "whitehouse_news.xml").read_bytes())


# the feed parses into 30 items with every field filled and UTC dates
def test_parse_feed():
    items = load_items()
    assert len(items) == 30
    first = items[0]
    assert first["guid"] == "https://www.whitehouse.gov/?p=58848"
    assert first["link"].startswith("https://www.whitehouse.gov/")
    assert first["creator"] == "The White House"
    assert first["categories"] == ["Releases"]
    assert first["content"] != ""
    assert first["published_at"].tzinfo == timezone.utc


# an item with several <category> tags keeps all of them, in order
def test_parse_feed_several_categories():
    item = load_items()[13]
    assert item["categories"] == ["Presidential Actions", "Executive Orders"]


# html_to_text drops the site menu and the "The post ... appeared first on" footer
def test_html_to_text_drops_menu_and_footer():
    assert wh.html_to_text(MENU_HTML) == "Real text.\n\nPoint one"


# an executive order becomes a Record with its category tags and the full order as body
def test_to_record_executive_order():
    item = load_items()[13]
    record = wh.to_record(item)
    assert record.source == "whitehouse"
    assert record.source_id == "https://www.whitehouse.gov/?p=56123"
    assert record.url == item["link"]
    assert record.headline == item["title"]
    assert record.author == "The White House"
    assert record.tags == ["whitehouse", "wh:presidential_actions", "wh:executive_orders"]
    assert record.body.startswith("By the authority vested in me as President")
    assert record.body.endswith("December 11, 2026.")
    assert record.collected_at.tzinfo == timezone.utc


# the summary is the feed's excerpt as plain text: no HTML tags, no footer
def test_to_record_summary():
    record = wh.to_record(load_items()[13])
    assert record.summary.startswith("By the authority vested in me as President")
    assert "<p>" not in record.summary
    assert "appeared first on" not in record.summary


# category names become tags: lowercase, "&" -> "and", spaces -> "_"
def test_to_record_category_tags():
    items = load_items()
    assert wh.to_record(items[4]).tags == ["whitehouse", "wh:fact_sheets"]
    assert wh.to_record(items[5]).tags == ["whitehouse", "wh:briefings_and_statements"]


# every item in the real feed gets a non-empty body with no menu or footer left in it
def test_every_body_clean():
    for item in load_items():
        body = wh.to_record(item).body
        assert body != ""
        assert "Select Category" not in body
        assert "appeared first on" not in body
