"""BoJ adapter: fetches the Bank of Japan's English what's-new RSS feed (monetary policy items only) and its speeches list page, then each item's PDF or page.
Input: the feed, list and item URLs; output: raw XML, HTML and PDF files saved under data/raw/boj/ and a Record for each item."""
import io
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

from news_terminal.record import Record
from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR, save_raw

FEED_URL = "https://www.boj.or.jp/en/rss/whatsnew.xml"
SPEECHES_URL = "https://www.boj.or.jp/en/about/press/koen_{year}/index.htm"
BASE = "https://www.boj.or.jp"
TOKYO = ZoneInfo("Asia/Tokyo")
BOJ_DIR = RAW_DIR / "boj"


def fetch_feed() -> bytes:
    """
    downloads the BoJ English feed, saves a raw copy only when it changed, and returns the XML bytes
    """
    return rss.fetch_feed(FEED_URL, BOJ_DIR / "feed")


def parse_feed(xml: bytes) -> list[dict]:
    """
    turn the xml bytes into a list of dicts, keeping only monetary policy items (links under /en/mopo/)
    """
    root = ET.fromstring(xml)
    items = []
    for item in root.iter("item"):
        link = item.findtext("link").replace("http://", "https://")
        if "/en/mopo/" not in link:
            continue
        items.append({
            "id": link.rsplit("/", 1)[-1].rsplit(".", 1)[0],
            "link": link,
            "title": item.findtext("title").strip(),
            "author": "",
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def fetch_speeches(year: int) -> bytes:
    """
    downloads one year's speeches table, saves a raw copy only when it changed, and returns the HTML bytes (b"" if that year's page doesn't exist yet)
    """
    resp = requests.get(SPEECHES_URL.format(year=year), headers=rss.HEADERS, timeout=30)
    if resp.status_code == 404:
        return b""
    resp.raise_for_status()
    folder = BOJ_DIR / "speeches" / str(year)
    saved = sorted(folder.glob("*.htm"))
    if not saved or saved[-1].read_bytes() != resp.content:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        save_raw(folder / f"{stamp}.htm", resp.content)
    return resp.content


def parse_speeches(html: bytes) -> list[dict]:
    """
    turn the speeches table into a list of dicts (same keys as parse_feed), dated midnight Tokyo time on the speech date
    """
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for row in soup.select("table tr"):
        cells = row.find_all("td")
        if len(cells) != 3 or cells[2].a is None:
            continue
        month, day, year = cells[0].get_text(" ", strip=True).split()
        date = datetime.strptime(f"{month[:3]} {day.strip(',')} {year}", "%b %d %Y")
        link = BASE + cells[2].a["href"]
        items.append({
            "id": link.rsplit("/", 1)[-1].rsplit(".", 1)[0],
            "link": link,
            "title": cells[2].get_text(" ", strip=True),
            "author": cells[1].get_text(" ", strip=True),
            "published_at": date.replace(tzinfo=TOKYO),
        })
    return items


def fetch_item(item: dict) -> bytes:
    """
    gets an item's PDF or page and saves it, or reads the saved copy if it was fetched before
    """
    path = BOJ_DIR / "items" / item["link"].rsplit("/", 1)[-1]
    if path.exists():
        return path.read_bytes()
    resp = requests.get(item["link"], headers=rss.HEADERS, timeout=30)
    resp.raise_for_status()
    save_raw(path, resp.content)
    return resp.content


def parse_item(data: bytes) -> str:
    """
    pull the text out of a PDF (every page, with pypdf) or a speech page (main div.outline), joined with blank lines
    """
    if data.startswith(b"%PDF"):
        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()
    soup = BeautifulSoup(data, "html.parser")
    body = soup.select_one("main div.outline")
    if body is None:
        return ""
    blocks = [b.get_text(" ", strip=True) for b in body.find_all(["h2", "h3", "p", "li"])]
    return "\n\n".join(b for b in blocks if b)


def to_record(item: dict, body: str) -> Record:
    """
    turn one parsed item plus its body into a Record, tagged boj, boj:speech or boj:<folder after /en/mopo/>, and boj:monetary_policy for rate decisions
    """
    if "/press/koen_" in item["link"]:
        kind = "speech"
    else:
        parts = item["link"].split("/")
        kind = parts[parts.index("mopo") + 1]
    tags = ["boj", "boj:" + kind]
    if kind == "mpmdeci" and item["id"].startswith("k"):
        tags.append("boj:monetary_policy")

    return Record(
        source="boj",
        source_id=item["id"],
        url=item["link"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        body=body,
        author=item["author"],
        tags=tags,
    )