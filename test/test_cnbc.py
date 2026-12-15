from datetime import timezone
from pathlib import Path

from news_terminal.sources import cnbc

FIXTURES = Path(__file__).parent / "fixtures"

# a tiny feed with one sponsored item that has no description
SPONSORED_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:metadata="http://search.cnbc.com/rss/2.0/modules/siteContentMetadata" version="2.0">
  <channel>
    <item>
      <link>https://www.cnbc.com/ad.html</link>
      <guid isPermaLink="false">1</guid>
      <metadata:type>cnbcnewsstory</metadata:type>
      <metadata:sponsored>true</metadata:sponsored>
      <title>An ad</title>
      <pubDate>Mon, 14 Dec 2026 17:51:44 GMT</pubDate>
    </item>
  </channel>
</rss>"""


# the saved CNBC Politics feed, parsed
def load_items():
    return cnbc.parse_feed((FIXTURES / "cnbc_politics.xml").read_bytes())


# the feed parses into 30 items with every field filled and UTC dates
def test_parse_feed():
    items = load_items()
    assert len(items) == 30
    first = items[0]
    assert first["guid"] == "108569970"
    assert first["link"].startswith("https://www.cnbc.com/")
    assert first["type"] == "cnbcnewsstory"
    assert first["sponsored"] is False
    assert first["description"] != ""
    assert first["published_at"].tzinfo == timezone.utc


# an AP/Reuters story is marked as a wire story
def test_parse_feed_wire_story():
    items = load_items()
    assert items[5]["guid"] == "108569801"
    assert items[5]["type"] == "wirestory"


# a sponsored item is flagged, and a missing description becomes ""
def test_parse_feed_sponsored_no_description():
    item = cnbc.parse_feed(SPONSORED_XML)[0]
    assert item["sponsored"] is True
    assert item["description"] == ""


# a story becomes a Record with no body and one tag per section
def test_to_record_news_story():
    item = load_items()[0]
    record = cnbc.to_record(item, ["politics", "top_news"])
    assert record.source == "cnbc"
    assert record.source_id == "108569970"
    assert record.url == item["link"]
    assert record.headline == item["title"]
    assert record.summary == item["description"]
    assert record.body == ""
    assert record.tags == ["cnbc", "cnbc:politics", "cnbc:top_news"]
    assert record.collected_at.tzinfo == timezone.utc


# a wire story also gets the cnbc:wire tag
def test_to_record_wire_story():
    item = load_items()[5]
    record = cnbc.to_record(item, ["politics"])
    assert record.tags == ["cnbc", "cnbc:politics", "cnbc:wire"]
