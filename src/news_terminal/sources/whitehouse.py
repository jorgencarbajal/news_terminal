"""White House adapter: fetches whitehouse.gov's RSS feeds, which carry each item's full text.
Input: feed URLs; output: raw XML saved under data/raw/whitehouse/ and a Record for each item."""
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from news_terminal.record import Record
from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR

FEEDS = {
    "news": "https://www.whitehouse.gov/news/feed/",
    "presidential_actions": "https://www.whitehouse.gov/presidential-actions/feed/",
    "briefings_statements": "https://www.whitehouse.gov/briefings-statements/feed/",
}
WH_DIR = RAW_DIR / "whitehouse"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"
DC = "{http://purl.org/dc/elements/1.1/}"


def fetch_feed(name: str, url: str) -> bytes:
    """
    downloads one White House feed, saves a raw copy only when it changed, and returns the XML bytes
    """
    return rss.fetch_feed(url, WH_DIR / "feeds" / name)


def parse_feed(xml: bytes) -> list[dict]:
    """
    turn the xml bytes into a list of dicts, one per item, with the full HTML text and all its categories
    """
    root = ET.fromstring(xml)
    items = []
    for item in root.iter("item"):
        items.append({
            "guid": item.findtext("guid"),
            "link": item.findtext("link"),
            "title": item.findtext("title"),
            "creator": item.findtext(DC + "creator") or "",
            "categories": [c.text for c in item.findall("category")],
            "description": item.findtext("description") or "",
            "content": item.findtext(CONTENT + "encoded") or "",
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def html_to_text(html: str) -> str:
    """
    turn an item's HTML into plain text: paragraphs and list items joined with blank lines
    """
    soup = BeautifulSoup(html, "html.parser")
    # v1: also picked up the site menu and the WordPress footer
    # blocks = soup.find_all(["p", "li"])
    # return "\n\n".join(b.get_text(" ", strip=True) for b in blocks)
    for topper in soup.select(".wp-block-whitehouse-topper"):
        topper.decompose()
    blocks = [b.get_text(" ", strip=True) for b in soup.find_all(["p", "li"])]
    if blocks and blocks[-1].startswith("The post "):
        blocks.pop()
    return "\n\n".join(blocks)


def to_record(item: dict) -> Record:
    """
    turn one parsed item into a Record, tagged with its White House categories
    """
    tags = ["whitehouse"]
    for c in item["categories"]:
        tags.append("wh:" + c.lower().replace("&", "and").replace(" ", "_"))

    return Record(
        source="whitehouse",
        source_id=item["guid"],
        url=item["link"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        body=html_to_text(item["content"]),
        summary=html_to_text(item["description"]),
        author=item["creator"],
        tags=tags,
    )