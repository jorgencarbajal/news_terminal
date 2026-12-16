"""Truth Social adapter: fetches trumpstruth.org's RSS feed of Trump's Truth Social posts.
Input: the feed URL; output: raw XML saved under data/raw/truthsocial/ and a Record for each post."""
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from news_terminal.record import Record
from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR

FEED_URL = "https://www.trumpstruth.org/feed"
TS_DIR = RAW_DIR / "truthsocial"
TRUTH = "{https://truthsocial.com/ns}"
ARCHIVE = "{https://www.trumpstruth.org/rss-extensions}"


def fetch_feed() -> bytes:
    """
    downloads the Truth Social feed, saves a raw copy only when it changed, and returns the XML bytes
    """
    return rss.fetch_feed(FEED_URL, TS_DIR / "feed")


def parse_feed(xml: bytes) -> list[dict]:
    """
    turn the xml bytes into a list of dicts, one per post
    """
    root = ET.fromstring(xml)
    items = []
    for item in root.iter("item"):
        items.append({
            "original_id": item.findtext(TRUTH + "originalId"),
            "original_url": item.findtext(TRUTH + "originalUrl"),
            "link": item.findtext("link"),
            "title": item.findtext("title"),
            "post_type": item.findtext(ARCHIVE + "postType") or "",
            "description": item.findtext("description") or "",
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def html_to_text(html: str) -> str:
    """
    turn a post's HTML into plain text: one paragraph per block, empty ones dropped
    """
    soup = BeautifulSoup(html, "html.parser")
    blocks = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    return "\n\n".join(b for b in blocks if b)


def to_record(item: dict) -> Record:
    """
    turn one parsed post into a Record, tagged with its post type
    """
    return Record(
        source="truthsocial",
        source_id=item["original_id"],
        url=item["original_url"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        body=html_to_text(item["description"]),
        author="Donald J. Trump",
        tags=["truthsocial", "ts:" + item["post_type"]],
    )