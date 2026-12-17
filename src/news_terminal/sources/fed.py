"""Fed Board adapter: fetches the Fed's RSS feeds and article pages and parses them.
Input: feed and page URLs; output: raw XML/HTML saved under data/raw/fed/ and a Record for each item."""

import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from bs4 import BeautifulSoup

import requests

from news_terminal.store.raw import RAW_DIR, save_raw
from news_terminal.record import Record
from news_terminal.sources import rss

FEEDS = {
    "press_all": "https://www.federalreserve.gov/feeds/press_all.xml",
    "speeches_and_testimony": "https://www.federalreserve.gov/feeds/speeches_and_testimony.xml",
}
HEADERS = {"User-Agent": "news-terminal/0.1 (personal project)"}
FED_DIR = RAW_DIR / "fed"


def fetch_feed(name: str, url: str) -> bytes:
    """
    downloads one Fed feed, saves a raw copy only when it changed since the last save, and returns the XML bytes for parsing
    """
    # resp = requests.get(url, headers=HEADERS, timeout=30)
    # resp.raise_for_status()

    # folder = FED_DIR / "feeds" / name
    # saved = sorted(folder.glob("*.xml"))
    # if not saved or saved[-1].read_bytes() != resp.content:
    #     stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    #     save_raw(folder / f"{stamp}.xml", resp.content)
    # return resp.content
    return rss.fetch_feed(url, FED_DIR / "feeds" / name)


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
            "description": item.findtext("description"),
            "category": item.findtext("category"),
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def fetch_page(url: str) -> bytes:
    """
    gets an article page and saves it if it isnt already saved
    """
    path = FED_DIR / "pages" / url.rsplit("/", 1)[-1]
    if path.exists():
        return path.read_bytes()
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    save_raw(path, resp.content)
    return resp.content


def parse_page(html: bytes) -> str:
    """
    Pull the article text out of a Fed page's HTML: the paragraphs and list items in the body div, joined with blank lines.
    """
    soup = BeautifulSoup(html, "html.parser")
    body = (soup.select_one("#article .col-md-8:not(.heading)")
            or soup.select_one("#article")
            or soup.select_one("#content"))
    if body is None:
        return ""
    blocks = body.find_all(["p", "li"])
    return "\n\n".join(b.get_text(" ", strip=True) for b in blocks)


def linked_pages(html: bytes) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    urls = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        is_minutes = "/fomcminutes" in href and href.endswith(".htm")
        is_note = "/pressreleases/monetary" in href and href.endswith("a1.htm")
        if is_minutes or is_note:
            urls.append("https://www.federalreserve.gov" + href)
    return urls


def to_record(item: dict, body: str, subtype: str = "") -> Record:
    """
    turn one feed item plus the body into a Record
    """
    category = item["category"]
    if not subtype:
        subtype = category.lower().replace(" ", "_")
    author = ""
    if category in ("Speech", "Testimony"):
        author = item["title"].split(",")[0]
    summary = item["description"] if item["description"] != item["title"] else ""

    return Record(
        source="fed_board",
        source_id=item["guid"],
        url=item["link"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        body=body,
        summary=summary,
        author=author,
        tags=["fed", "fed:" + subtype],
    )