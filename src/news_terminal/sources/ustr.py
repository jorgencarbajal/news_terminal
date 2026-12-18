"""USTR adapter: fetches ustr.gov's RSS feed (newest 10 items, about a week), which carries each item's full text.
Input: the feed URL; output: raw XML saved under data/raw/ustr/ and a Record for each item."""
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from news_terminal.record import Record
from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR

FEED_URL = "https://ustr.gov/rss.xml"
USTR_DIR = RAW_DIR / "ustr"
DC = "{http://purl.org/dc/elements/1.1/}"


def fetch_feed() -> bytes:
    """
    downloads the USTR feed, saves a raw copy only when it changed, and returns the XML bytes
    """
    return rss.fetch_feed(FEED_URL, USTR_DIR / "feed")


def parse_feed(xml: bytes) -> list[dict]:
    """
    turn the xml bytes into a list of dicts, one per item, with the site's ID and the full HTML
    """
    root = ET.fromstring(xml)
    items = []
    for item in root.iter("item"):
        items.append({
            "id": item.findtext("guid").split()[0],
            "link": item.findtext("link"),
            "title": item.findtext("title").strip(),
            "creator": item.findtext(DC + "creator") or "",
            "html": item.findtext("description") or "",
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def html_to_text(html: str) -> str:
    """
    turn an item's HTML into plain text: the paragraphs and list items of its body, joined with blank lines
    """
    soup = BeautifulSoup(html, "html.parser")
    body = soup.find("div", class_="field--name-body") or soup
    blocks = [b.get_text(" ", strip=True) for b in body.find_all(["p", "li"])]
    return "\n\n".join(b for b in blocks if b and b != "###")


def to_record(item: dict) -> Record:
    """
    turn one parsed item into a Record, tagged ustr, trade and the item's kind from its link (e.g. ustr:press_releases)
    """
    tags = ["ustr", "trade"]
    parts = item["link"].split("/")
    if "press-office" in parts:
        tags.append("ustr:" + parts[parts.index("press-office") + 1].replace("-", "_"))

    return Record(
        source="ustr",
        source_id=item["id"],
        url=item["link"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        body=html_to_text(item["html"]),
        author=item["creator"],
        tags=tags,
    )