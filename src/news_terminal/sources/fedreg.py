"""Federal Register adapter: presidential and trade-agency documents (USTR, BIS, ITA, USITC) from public inspection (a day early) and published.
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
# v1: presidential documents only
# PI_PARAMS = {"fields[]": ["document_number", "type", "title", "filed_at", "publication_date",
#                           "filing_type", "html_url", "raw_text_url"]}
# v2: adds agencies, to keep trade documents too
PI_PARAMS = {"fields[]": ["document_number", "type", "title", "filed_at", "publication_date",
                          "filing_type", "agencies", "html_url", "raw_text_url"]}

DOCS_URL = "https://www.federalregister.gov/api/v1/documents.json"
DOCS_PARAMS = {
    "conditions[type][]": "PRESDOCU",
    "order": "newest",
    "per_page": 20,
    "fields[]": ["document_number", "title", "subtype", "executive_order_number", "signing_date",
                 "publication_date", "html_url", "raw_text_url"],
}
TRADE_AGENCIES = {
    "trade-representative-office-of-united-states": "ustr",
    "industry-and-security-bureau": "bis",
    "international-trade-administration": "ita",
    "international-trade-commission": "usitc",
}
TRADE_PARAMS = {
    "conditions[agencies][]": list(TRADE_AGENCIES),
    "order": "newest",
    "per_page": 100,
    "fields[]": ["document_number", "title", "type", "subtype", "agencies", "executive_order_number",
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


def trade_agency(agencies: list[dict]) -> str | None:
    """
    returns the short name of the first trade agency in a document's agencies list (e.g. "bis"), or None if there is none
    """
    for a in agencies:
        slug = a.get("slug")
        if slug in TRADE_AGENCIES:
            return TRADE_AGENCIES[slug]
    return None   


def parse_pi(data: dict) -> list[dict]:
    """
    keep the presidential and trade-agency documents from current.json, one dict each, with the EO number from the title if there is one and the trade agency's short name if there is one
    """
    items = []
    for doc in data["results"]:
        # agency = None
        # for a in doc["agencies"]:
        #     slug = a.get("slug")
        #     if slug in TRADE_AGENCIES:
        #         agency = TRADE_AGENCIES[slug]
        #         break
        agency = trade_agency(doc["agencies"])

        # v1: presidential documents only
        # if doc["type"] != "Presidential Document":
        # v2: also keep documents from a trade agency
        if doc["type"] != "Presidential Document" and agency is None:
            continue

        match = EO_RE.search(doc["title"])

        items.append({
            "document_number": doc["document_number"],
            "title": doc["title"].strip(),
            "published_at": datetime.fromisoformat(doc["filed_at"]),
            "url": doc["html_url"],
            "raw_text_url": doc["raw_text_url"],
            "eo": match.group(1) if match else None,
            # v1: "subtype": None,
            # v2: trade docs use their type (Rule, Notice, Proposed Rule); presidential docs stay None
            "subtype": None if agency is None else doc["type"],
            "agency": agency,
        })
    return items


def parse_docs(data: dict) -> list[dict]:
    """
    turn a published documents list (presidential or trade agencies) into dicts with the same keys as parse_pi
    """

    items = []
    for doc in data["results"]:
        agency = trade_agency(doc.get("agencies", []))
        day = datetime.fromisoformat(doc["publication_date"]).replace(tzinfo=NY)
        items.append({
            "document_number": doc["document_number"],
            "title": doc["title"].strip(),
            "published_at": day.astimezone(timezone.utc),
            "url": doc["html_url"],
            "raw_text_url": doc["raw_text_url"],
            "eo": doc["executive_order_number"],
            # v1: "subtype": doc["subtype"],
            # v2: trade docs use their type (Rule, Notice, Proposed Rule); presidential docs keep their subtype
            "subtype": doc["subtype"] if agency is None else doc["type"],
            "agency": agency,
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
    turn one parsed document into a Record, tagged with its subtype and EO number when known, plus trade and agency:<name> for trade documents
    """
    tags = ["fedreg"]
    if item["subtype"]:
        tags.append("fr:" + item["subtype"].lower().replace(" ", "_"))
    if item["eo"]:
        tags.append("eo:" + item["eo"])
    if item["agency"]:
        tags += ["trade", "agency:" + item["agency"]]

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