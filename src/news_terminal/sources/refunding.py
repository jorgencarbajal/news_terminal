"""Treasury quarterly refunding adapter: the "most recent documents" page on home.treasury.gov, its press releases (as articles) and its files (PDF/XML/XLS, raw only).
Input: the list page URL; output: raw HTML and files saved under data/raw/treasury/refunding/ and a Record for each press release."""
import re
import requests

from bs4 import BeautifulSoup
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from urllib.parse import urljoin

from news_terminal.record import Record
from news_terminal.sources import rss, treasury
from news_terminal.store.raw import save_raw

BASE_URL = "https://home.treasury.gov"
LIST_URL = BASE_URL + "/policy-issues/financing-the-government/quarterly-refunding/most-recent-quarterly-refunding-documents"
QR_DIR = treasury.TREASURY_DIR / "refunding"
NEW_YORK = ZoneInfo("America/New_York")
KINDS = {"Financing Estimates": "financing_estimates", "Economic Policy Statements": "econ_policy", "Policy Statement": "policy_statement", "TBAC Report": "tbac_report", "TBAC Minutes": "tbac_minutes"}


def parse_list(html: bytes) -> list[dict]:
    """
    reads the list page's "DOCUMENTS RELEASED at ..." groups; returns one dict per link: title, full url, and the group's release time in UTC
    """
    soup = BeautifulSoup(html, "html.parser")
    links, released = [], None
    for tag in soup.select_one("div.field--name-field-page-body").find_all(["h3", "a"]):
        if tag.name == "h3":
            text = tag.get_text(" ", strip=True).split(" at ", 1)[1]
            released = datetime.strptime(text, "%I:%M %p %A, %B %d, %Y").replace(tzinfo=NEW_YORK).astimezone(timezone.utc)
        elif released:
            links.append({"title": tag.get_text(" ", strip=True).replace("\u200b", ""), "url": urljoin(BASE_URL, tag["href"]),
                          "released_at": released})
    return links


def fetch_doc(link: dict) -> bytes:
    """
    gets one document (a press release page or a PDF/XML/XLS file) and saves it under docs/, or reads the saved copy if it was fetched before
    """
    name = link["url"].rsplit("/", 1)[1]
    path = QR_DIR / "docs" / (name if "." in name else name + ".html")
    if path.exists():
        return path.read_bytes()
    resp = requests.get(link["url"], headers=rss.HEADERS, timeout=60)
    resp.raise_for_status()
    save_raw(path, resp.content)
    return resp.content


def parse_page(html: bytes) -> str:
    """
    pulls a press release's text: headings, paragraphs and list items joined with blank lines; each table row becomes one line with its cells split by " | "
    """
    body = BeautifulSoup(html, "html.parser").select_one("div.field--name-field-news-body")
    if body is None:
        return ""
    blocks = []
    for tag in body.find_all(["h3", "p", "li", "tr"]):
        if tag.name == "tr":
            blocks.append(" | ".join(c.get_text(" ", strip=True) for c in tag.find_all(["th", "td"])))
        elif not tag.find_parent("table"):
            blocks.append(tag.get_text(" ", strip=True))
    return "\n\n".join(b for b in blocks if b)


def to_record(link: dict, body: str) -> Record:
    """
    turns one press release link plus its body into a Record (source treasury_qr), tagged treasury, refunding, qr:<kind> and qr:<year>q<n>
    """
    kind = "other"
    for k, v in KINDS.items():
        if link["title"].startswith(k):
            kind = v
            break
    quarter = re.search(r"(\d{4}) - (\d)\w\w Quarter", link["title"])
    tags = ["treasury", "refunding", "qr:" + kind] + ([f"qr:{quarter[1]}q{quarter[2]}"] if quarter else [])
    return Record(
        source="treasury_qr",
        source_id=link["url"].rsplit("/", 1)[1],
        url=link["url"],
        headline=link["title"],
        published_at=link["released_at"],
        collected_at=datetime.now(timezone.utc),
        body=body,
        tags=tags,
    )