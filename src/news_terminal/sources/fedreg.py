"""Federal Register adapter: presidential documents from public inspection (a day early) and published.
Input: the Federal Register JSON API; output: raw JSON and text saved under data/raw/fedreg/ and a Record for each document."""
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup

import requests

from news_terminal.record import Record
from news_terminal.store.raw import RAW_DIR, save_raw
from news_terminal.sources.rss import HEADERS

PI_URL = "https://www.federalregister.gov/api/v1/public-inspection-documents/current.json"
PI_PARAMS = {"fields[]": ["document_number", "type", "title", "filed_at", "publication_date",
                          "filing_type", "html_url", "raw_text_url"]}

DOCS_URL = "https://www.federalregister.gov/api/v1/documents.json"
DOCS_PARAMS = {
    "conditions[type][]": "PRESDOCU",
    "order": "newest",
    "per_page": 20,
    "fields[]": ["document_number", "title", "subtype", "executive_order_number", "signing_date",
                 "publication_date", "html_url", "raw_text_url"],
}

FR_DIR = RAW_DIR / "fedreg"
EO_RE = re.compile(r"\(EO (\d+)\)")
NY = ZoneInfo("America/New_York")


def fetch_json(url: str, params: dict, folder: Path) -> dict:
    """
    downloads one API list, saves a raw copy in folder only when it changed since the last save, and returns the parsed JSON
    """
    resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
    resp.raise_for_status()

    saved = sorted(folder.glob("*.json"))

    if not saved or saved[-1].read_bytes() != resp.content:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        save_raw(folder / f"{stamp}.json", resp.content)
    return resp.json()


def fetch_text(url: str, path: Path) -> str:
    """
    returns one document's raw text, downloading and saving it to path only the first time
    """
    if path.exists():
        data = path.read_bytes()
    else:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        data = resp.content
        save_raw(path, data)
    return data.decode("utf-8", errors="replace")


def parse_pi(data: dict) -> list[dict]:
    """
    keep only the presidential documents from current.json, one dict each, with the EO number from the title if there is one
    """
    items = []
    for doc in data["results"]:
        if doc["type"] != "Presidential Document":
            continue
        match = EO_RE.search(doc["title"])
        items.append({
            "document_number": doc["document_number"],
            "title": doc["title"].strip(),
            "published_at": datetime.fromisoformat(doc["filed_at"]),
            "url": doc["html_url"],
            "raw_text_url": doc["raw_text_url"],
            "eo": match.group(1) if match else None,
            "subtype": None,
        })
    return items


def parse_docs(data: dict) -> list[dict]:
    """
    turn the published presidential documents list into dicts with the same keys as parse_pi
    """
    items = []
    for doc in data["results"]:
        day = datetime.fromisoformat(doc["publication_date"]).replace(tzinfo=NY)
        items.append({
            "document_number": doc["document_number"],
            "title": doc["title"].strip(),
            "published_at": day.astimezone(timezone.utc),
            "url": doc["html_url"],
            "raw_text_url": doc["raw_text_url"],
            "eo": doc["executive_order_number"],
            "subtype": doc["subtype"],
        })
    return items


def text_to_body(text: str) -> str:
    """
    turn a raw text file into the body: keep only the <pre> part of published HTML, and drop null characters Postgres rejects
    """
    if "<pre>" in text:
        text = BeautifulSoup(text, "html.parser").find("pre").get_text()
    return text.replace("\x00", "").strip()


def to_record(item: dict, source: str, body: str) -> Record:
    """
    turn one parsed document into a Record, tagged with its subtype and EO number when known
    """
    tags = ["fedreg"]
    if item["subtype"]:
        tags.append("fr:" + item["subtype"].lower().replace(" ", "_"))
    if item["eo"]:
        tags.append("eo:" + item["eo"])

    return Record(
        source=source,
        source_id=item["document_number"],
        url=item["url"],
        headline=item["title"],
        published_at=item["published_at"],
        collected_at=datetime.now(timezone.utc),
        body=body,
        tags=tags,
    )