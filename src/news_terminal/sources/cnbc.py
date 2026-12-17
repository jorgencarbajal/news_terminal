"""CNBC adapter: fetches CNBC's RSS feeds and parses them (feed only, no article pages).
Input: feed URLs; output: raw XML saved under data/raw/cnbc/ and a Record for each item."""
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

from news_terminal.store.raw import RAW_DIR, save_raw
from news_terminal.record import Record
from news_terminal.sources import rss

BASE = "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id="
FEEDS = {
    "top_news": BASE + "100003114",
    "world": BASE + "100727362",
    "business": BASE + "10001147",
    "economy": BASE + "20910258",
    "finance": BASE + "10000664",
    "investing": BASE + "15839069",
    "earnings": BASE + "15839135",
    "tech": BASE + "19854910",
    "politics": BASE + "10000113",
}
HEADERS = {"User-Agent": "news-terminal/0.1 (personal project)"}
CNBC_DIR = RAW_DIR / "cnbc"
META = "{http://search.cnbc.com/rss/2.0/modules/siteContentMetadata}"


def fetch_feed(name: str, url: str) -> bytes:
    """
    downloads one CNBC feed, saves a raw copy only when it changed since the last save, and returns the XML bytes for parsing
    """    
    # resp = requests.get(url, headers=HEADERS, timeout=30)
    # resp.raise_for_status()

    # folder = CNBC_DIR / "feeds" / name
    # saved = sorted(folder.glob("*.xml"))
    # if not saved or saved[-1].read_bytes() != resp.content:
    #     stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    #     save_raw(folder / f"{stamp}.xml", resp.content)
    # return resp.content
    return rss.fetch_feed(url, CNBC_DIR / "feeds" / name)


def parse_feed(xml: bytes) -> list[dict]:
    """
    turn the xml bytes into a list of dicts
    """
    root = ET.fromstring(xml)
    items = []
    for item in root.iter("item"):
        items.append({
            "guid": item.findtext("guid"),
            "link": item.findtext("link"),
            "title": item.findtext("title"),
            "description": item.findtext("description") or "",
            "type": item.findtext(META + "type"),
            "sponsored": item.findtext(META + "sponsored") == "true",
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def to_record(item: dict, sections: list[str]) -> Record:
    """
    turn one item and the sections it belongs to into a Record
    """
    tags = ["cnbc"] + ["cnbc:" + s for s in sections]
    if item["type"] == "wirestory":
        tags.append("cnbc:wire")
    return Record(
        source="cnbc",
        source_id=item["guid"],
        url=item["link"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        summary=item["description"],
        tags=tags,
    )