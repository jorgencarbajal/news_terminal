from datetime import datetime, timezone
from pathlib import Path

from news_terminal.sources import bloomberg as bb

FIXTURES = Path(__file__).parent / "fixtures"


# the saved Bloomberg markets feed (Dec 18), parsed
def load_items():
    return bb.parse_feed((FIXTURES / "bloomberg_markets.xml").read_bytes())


# FEEDS builds one URL per section on www.bloomberg.com (not the feeds.bloomberg.com redirect)
def test_feeds():
    assert len(bb.FEEDS) == 8
    assert bb.FEEDS["markets"] == "https://www.bloomberg.com/feeds/markets/news.rss"
    assert all(url.startswith("https://www.bloomberg.com/feeds/") for url in bb.FEEDS.values())


# the feed parses into 20 items with unique guids, a summary each, and UTC dates
def test_parse_feed():
    items = load_items()
    assert len(items) == 20
    assert len({i["guid"] for i in items}) == 20
    assert all(i["description"] != "" for i in items)
    assert all(i["published_at"].tzinfo == timezone.utc for i in items)


# a video item: same fields as an article, but its link is under /news/videos/ and it has no author
def test_parse_feed_video():
    item = next(i for i in load_items() if i["guid"] == "TQ82ZUVTTCZO00")
    assert item["title"] == "BOJ Raises Rates, Capping 2026 With Most Hikes Since 1989"
    assert item["link"] == "https://www.bloomberg.com/news/videos/2026-12-18/boj-raises-rates-ending-2026-with-third-hike-video"
    assert item["description"].startswith("The Bank of Japan raised its benchmark interest rate")
    assert item["creator"] == ""


# the Markets Wrap: its pubDate is the story's first time, not the time of its latest headline
def test_parse_feed_markets_wrap():
    wrap = load_items()[0]
    assert wrap["guid"] == "TQ7HP5R24UA600"
    assert wrap["title"].endswith(": Markets Wrap")
    assert wrap["creator"] == "Shikhar Balwani"
    assert wrap["published_at"] == datetime(2026, 12, 17, 22, 19, 55, tzinfo=timezone.utc)


# items with no <dc:creator> get an empty author instead of None
def test_parse_feed_missing_creator():
    assert sum(1 for i in load_items() if i["creator"] == "") == 3


# a story becomes a Record with the guid as source_id, the summary, no body, its section tag and its kind tag
def test_to_record():
    item = load_items()[0]
    record = bb.to_record(item, ["markets"])
    assert record.source == "bloomberg"
    assert record.source_id == "TQ7HP5R24UA600"
    assert record.url == item["link"]
    assert record.headline == item["title"]
    assert record.summary == item["description"]
    assert record.body == ""
    assert record.author == "Shikhar Balwani"
    assert record.tags == ["bloomberg", "bloomberg:markets", "bloomberg:articles"]
    assert record.collected_at.tzinfo == timezone.utc


# a story in two sections gets both section tags, in order, then its kind tag
def test_to_record_two_sections():
    record = bb.to_record(load_items()[0], ["markets", "economics"])
    assert record.tags == ["bloomberg", "bloomberg:markets", "bloomberg:economics", "bloomberg:articles"]


# the kind tag comes from the piece of the link after /news/; live-blog becomes live_blog
def test_to_record_kind_tags():
    video = next(i for i in load_items() if i["guid"] == "TQ82ZUVTTCZO00")
    assert bb.to_record(video, ["markets"]).tags[-1] == "bloomberg:videos"
    blog = load_items()[0] | {"link": "https://www.bloomberg.com/news/live-blog/2026-12-17/fed-decision"}
    assert bb.to_record(blog, ["economics"]).tags[-1] == "bloomberg:live_blog"


# a link without /news/ gets no kind tag instead of crashing
def test_to_record_no_kind_tag():
    item = load_items()[0] | {"link": "https://www.bloomberg.com/opinion/some-column"}
    assert bb.to_record(item, ["bview"]).tags == ["bloomberg", "bloomberg:bview"]
