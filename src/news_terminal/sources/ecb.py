"""ECB adapter: fetches the ECB's press RSS feed (decisions, press conferences, speeches, interviews) and each item's page.
Input: the feed and page URLs; output: raw XML/HTML saved under data/raw/ecb/ and a Record for each item."""
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests
from bs4 import BeautifulSoup

from news_terminal.record import Record
from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR, save_raw

FEED_URL = "https://www.ecb.europa.eu/rss/press.html"
ECB_DIR = RAW_DIR / "ecb"

def fetch_feed() -> bytes:
    """
    downloads the ECB feed, saves a raw copy only when it changed, and returns the XML bytes
    """
    return rss.fetch_feed(FEED_URL, ECB_DIR / "feed")


def parse_feed(xml: bytes) -> list[dict]:
    """
    turn the xml bytes into a list of dicts, one per item, with the page ID taken from the link
    """
    root = ET.fromstring(xml)
    items = []
    for item in root.iter("item"):
        link = item.findtext("link").replace("europa.eu//", "europa.eu/")
        items.append({
            "id": link.rsplit("/", 1)[-1].split(".en.")[0],
            "link": link,
            "title": item.findtext("title").strip(),
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def fetch_page(item: dict) -> bytes:
    """
    gets an item's page (HTML or PDF) and saves it, or reads the saved copy if it was fetched before
    """
    path = ECB_DIR / "pages" / item["link"].rsplit("/", 1)[-1]
    if path.exists():
        return path.read_bytes()
    resp = requests.get(item["link"], headers=rss.HEADERS, timeout=30)
    resp.raise_for_status()
    save_raw(path, resp.content)
    return resp.content


def parse_page(html: bytes) -> str:
    """
    pull the text out of an ECB page: the headings, paragraphs and list items of main div.section, joined with blank lines (PDFs give "" for now)
    """
    if html.startswith(b"%PDF"):
        return ""
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one("main div.section")
    if body is None:
        return ""
    blocks = [b.get_text(" ", strip=True) for b in body.find_all(["h2", "h3", "p", "li"])]
    return "\n\n".join(b for b in blocks if b)


def to_record(item: dict, body: str) -> Record:
    """
    turn one parsed item plus its body into a Record, tagged ecb, ecb:<kind> from the link's folder, and ecb:monetary_policy for rate decisions
    """
    kinds = {"key": "speech", "inter": "interview", "press_conference": "press_conference",
             "pr": "press_release", "govcdec": "other_decisions"}
    parts = item["link"].split("/")
    folder = parts[parts.index("press") + 1]
    kind = kinds.get(folder, folder)

    tags = ["ecb", "ecb:" + kind]
    if item["id"].startswith("ecb.mp"):
        tags.append("ecb:monetary_policy")
    author = ""
    if kind in ("speech", "interview", "press_conference"):
        author = item["title"].split(":")[0]

    return Record(
        source="ecb",
        source_id=item["id"],
        url=item["link"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        body=body,
        author=author,
        tags=tags,
    )