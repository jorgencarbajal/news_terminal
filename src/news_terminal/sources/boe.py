"""BoE adapter: fetches the Bank of England's news, speeches and publications RSS feeds and each item's page.
Input: the feed and page URLs; output: raw XML and gzipped HTML saved under data/raw/boe/ and a Record for each item."""
import gzip
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests
from bs4 import BeautifulSoup

from news_terminal.record import Record
from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR, save_raw

FEEDS = {
    "news": "https://www.bankofengland.co.uk/rss/news",
    "speeches": "https://www.bankofengland.co.uk/rss/speeches",
    "publications": "https://www.bankofengland.co.uk/rss/publications",
}
KEEP_PUBLICATIONS = ["financial-stability-report", "agents-summary"]
BOE_DIR = RAW_DIR / "boe"

def fetch_feed(name: str, url: str) -> bytes:
    """
    downloads one BoE feed, saves a raw copy only when it changed, and returns the XML bytes
    """
    return rss.fetch_feed(url, BOE_DIR / "feeds" / name)


def parse_feed(xml: bytes) -> list[dict]:
    """
    turn the xml bytes into a list of dicts, one per item, with the guid's braces removed
    """
    root = ET.fromstring(xml)
    items = []
    for item in root.iter("item"):
        items.append({
            "id": item.findtext("guid").strip("{}"),
            "link": item.findtext("link"),
            "title": item.findtext("title").strip(),
            "description": (item.findtext("description") or "").strip(),
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def keep(item: dict, feed_name: str) -> bool:
    """
    True for every news and speech item; for publications, only those whose link folder is in KEEP_PUBLICATIONS
    """
    if feed_name != "publications":
        return True
    return item["link"].split("/")[3] in KEEP_PUBLICATIONS


def fetch_page(item: dict) -> bytes:
    """
    gets an item's page and saves it gzipped, or reads the saved copy if it was fetched before; returns the plain HTML bytes
    """
    path = BOE_DIR / "pages" / (item["id"] + ".html.gz")
    if path.exists():
        return gzip.decompress(path.read_bytes())
    resp = requests.get(item["link"], headers=rss.HEADERS, timeout=30)
    resp.raise_for_status()
    save_raw(path, gzip.compress(resp.content))
    return resp.content


def parse_page(html: bytes) -> str:
    """
    pull the text out of a BoE page: the headings, paragraphs and list items of the outermost content-block divs in main, joined with blank lines
    """
    soup = BeautifulSoup(html, "html.parser")
    pieces = []
    for block in soup.select("main div.content-block"):
        if block.find_parent("div", class_="content-block"):
            continue
        pieces += [b.get_text(" ", strip=True) for b in block.find_all(["h2", "h3", "p", "li"])]
    return "\n\n".join(p for p in pieces if p)


def to_record(item: dict, body: str) -> Record:
    """
    turn one parsed item plus its body into a Record, tagged boe, boe:<kind> from the link's first folder, and boe:monetary_policy for rate decisions
    """
    kind = item["link"].split("/")[3].replace("-", "_")
    tags = ["boe", "boe:" + kind]
    if kind == "monetary_policy_summary_and_minutes":
        tags.append("boe:monetary_policy")

    author = ""
    low = item["title"].lower()
    for marker in ("speech by ", "remarks by "):
        if marker in low:
            author = item["title"][low.index(marker) + len(marker):].strip()

    return Record(
        source="boe",
        source_id=item["id"],
        url=item["link"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        body=body,
        summary=item["description"],
        author=author,
        tags=tags,
    )