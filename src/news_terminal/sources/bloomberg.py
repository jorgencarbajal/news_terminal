"""Bloomberg adapter: fetches Bloomberg's public section RSS feeds (headline and one-sentence summary only, no article pages).
Input: feed URLs; output: raw XML saved under data/raw/bloomberg/ and a Record for each item."""
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from news_terminal.record import Record
from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR

BASE = "https://www.bloomberg.com/feeds/"
FEEDS = {name: BASE + name + "/news.rss" for name in ["markets", "economics", "politics", "technology", "industries", "bview", "businessweek", "crypto"]}
BB_DIR = RAW_DIR / "bloomberg"
DC = "{http://purl.org/dc/elements/1.1/}"


def fetch_feed(name: str, url: str) -> bytes:
    """
    downloads one Bloomberg feed, saves a raw copy only when it changed, and returns the XML bytes
    """
    return rss.fetch_feed(url, BB_DIR / "feeds" / name)


def parse_feed(xml: bytes) -> list[dict]:
    """
    turn the xml bytes into a list of dicts, one per item
    """
    root = ET.fromstring(xml)
    items = []
    for item in root.iter("item"):
        items.append({
            "guid": item.findtext("guid"),
            "link": item.findtext("link"),
            "title": item.findtext("title").strip(),
            "description": item.findtext("description") or "",
            "creator": item.findtext(DC + "creator") or "",
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def to_record(item: dict, sections: list[str]) -> Record:
    """
    turn one item and the sections it appeared in into a Record, tagged bloomberg and bloomberg:<section>
    """
    tags = ["bloomberg"] + ["bloomberg:" + s for s in sections]
    parts = item["link"].split("/")
    if "news" in parts:
        tags.append("bloomberg:" + parts[parts.index("news") + 1].replace("-", "_"))
    return Record(
        source="bloomberg",
        source_id=item["guid"],
        url=item["link"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        summary=item["description"],
        author=item["creator"],
        tags=tags
    )