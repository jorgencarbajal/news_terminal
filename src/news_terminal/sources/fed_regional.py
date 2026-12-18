"""Regional Fed adapter: speeches from the New York, Dallas, San Francisco and Richmond Feds (each bank's list page or feed, then each speech page).
Input: the banks' list URLs and speech pages; output: raw lists and pages saved under data/raw/fed_regional/<bank>/ and a Record for each speech (source fedr_<bank>)."""
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

from news_terminal.record import Record
from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR, save_raw

# list = where the bank lists its speeches; body = the block on a speech page that holds the text
BANKS = {
    "ny": {"list": "https://www.newyorkfed.org/newsevents/speeches", "body": "div.ts-article-text"},
    "dallas": {"list": "https://www.dallasfed.org/rss/speeches.xml", "body": "div.dal-main-content"},
    "sf": {"list": "https://www.frbsf.org/feed/?post_type=sffed_speeches", "body": "div.entry-content"},
    "richmond": {"list": "https://www.richmondfed.org/press_room/speeches", "body": "div.tmplt__content"},
}
# the live pipeline saves only speeches from this date on; older ones wait for a backfill
CUTOFF = datetime(2026, 1, 1, tzinfo=timezone.utc)
NEW_YORK = ZoneInfo("America/New_York")
FEDR_DIR = RAW_DIR / "fed_regional"


def parse_ny(html: bytes) -> list[dict]:
    """
    New York's list page (every speech back to 1996): one dict per table row with a speech link, dated midnight New York time
    (a few rows wrap the real link, e.g. to tellerwindow.newyorkfed.org, inside an outer link to "#")
    """
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for a in soup.select("tr a.paraHeader"):
        href = a["href"]
        if href == "#" and a.find("a", href=True):
            href = a.find("a", href=True)["href"]
        month, day, year = a.find_parent("tr").td.get_text(" ", strip=True).split()
        date = datetime.strptime(f"{month[:3]} {day.strip(',')} {year}", "%b %d %Y")
        title = a.get_text(" ", strip=True)
        items.append({
            "id": href.rstrip("/").rsplit("/", 1)[-1],
            "link": href if href.startswith("http") else "https://www.newyorkfed.org" + href,
            "title": title,
            "author": title.split(":")[0] if ":" in title else "",
            "summary": "",
            "published_at": date.replace(tzinfo=NEW_YORK),
        })
    return items


def parse_dallas(xml: bytes) -> list[dict]:
    """
    Dallas's speeches feed: one dict per item; links under /logan/ are President Logan's, the rest are other Dallas Fed leaders'
    """
    items = []
    for item in ET.fromstring(xml).iter("item"):
        link = item.findtext("link")
        items.append({
            "id": link.rstrip("/").rsplit("/", 1)[-1],
            "link": link,
            "title": item.findtext("title").strip(),
            "author": "Lorie K. Logan" if "/logan/" in link else "",
            "summary": (item.findtext("description") or "").strip(),
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def parse_sf(xml: bytes) -> list[dict]:
    """
    San Francisco's speeches feed: keeps only President Daly's speeches (the rest link to other Fed officials' speeches)
    """
    items = []
    for item in ET.fromstring(xml).iter("item"):
        link = item.findtext("link")
        if "/speeches/mary-c-daly/" not in link:
            continue
        items.append({
            "id": link.rstrip("/").rsplit("/", 1)[-1],
            "link": link,
            "title": item.findtext("title").strip(),
            "author": "Mary C. Daly",
            "summary": (item.findtext("description") or "").strip(),
            "published_at": parsedate_to_datetime(item.findtext("pubDate")),
        })
    return items


def parse_richmond(html: bytes) -> list[dict]:
    """
    Richmond's list page: one dict per data__row, with the date and time (New York time), speaker and summary from the row
    """
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for row in soup.select("div.data__row"):
        a = row.select_one("div.data__title a")
        if a is None:
            continue
        date = datetime.strptime(row.select_one("span.data__date")["data-date"], "%m/%d/%Y %H:%M")
        author = row.select_one("div.data__authors")
        summary = row.select_one("div.data__summary")
        items.append({
            "id": a["href"].rstrip("/").rsplit("/", 1)[-1],
            "link": "https://www.richmondfed.org" + a["href"],
            "title": a.get_text(" ", strip=True),
            "author": author.get_text(" ", strip=True) if author else "",
            "summary": summary.get_text(" ", strip=True) if summary else "",
            "published_at": date.replace(tzinfo=NEW_YORK),
        })
    return items


LIST_PARSERS = {"ny": parse_ny, "dallas": parse_dallas, "sf": parse_sf, "richmond": parse_richmond}


def fetch_list(bank: str) -> bytes:
    """
    downloads a bank's list page or feed and saves a raw copy only when its list of speech IDs changed
    (New York's and Richmond's pages carry tokens that change on every request, so comparing bytes would save a copy every run)
    """
    resp = requests.get(BANKS[bank]["list"], headers=rss.HEADERS, timeout=30)
    resp.raise_for_status()
    parse = LIST_PARSERS[bank]
    ext = "xml" if bank in ("dallas", "sf") else "html"
    folder = FEDR_DIR / bank / "lists"
    saved = sorted(folder.glob(f"*.{ext}"))
    new_ids = [i["id"] for i in parse(resp.content)]
    if not saved or [i["id"] for i in parse(saved[-1].read_bytes())] != new_ids:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        save_raw(folder / f"{stamp}.{ext}", resp.content)
    return resp.content


def fetch_page(bank: str, item: dict) -> bytes:
    """
    gets a speech page and saves it, or reads the saved copy if it was fetched before
    """
    path = FEDR_DIR / bank / "pages" / (item["id"] + ".html")
    if path.exists():
        return path.read_bytes()
    resp = requests.get(item["link"], headers=rss.HEADERS, timeout=30)
    resp.raise_for_status()
    save_raw(path, resp.content)
    return resp.content


def parse_page(bank: str, html: bytes) -> str:
    """
    pull the speech text out of a page: the headings, paragraphs and list items of the bank's body block, joined with blank lines
    """
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one(BANKS[bank]["body"])
    if body is None:
        return ""
    blocks = [b.get_text(" ", strip=True) for b in body.find_all(["h2", "h3", "p", "li"])]
    return "\n\n".join(b for b in blocks if b)


def to_record(bank: str, item: dict, body: str) -> Record:
    """
    turn one parsed speech plus its body into a Record (source fedr_<bank>), tagged fed_regional and fedr:<bank>
    """
    return Record(
        source="fedr_" + bank,
        source_id=item["id"],
        url=item["link"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        body=body,
        summary=item["summary"],
        author=item["author"],
        tags=["fed_regional", "fedr:" + bank],
    )
