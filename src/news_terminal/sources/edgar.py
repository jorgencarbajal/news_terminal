"""SEC EDGAR adapter: 8-K and 8-K/A filings from every company, with item codes, industry code and press releases.
Input: EDGAR's latest-filings feed, plus each filing's header, index page and documents; output: gzipped raw files under data/raw/edgar/ and a Record for each filing."""
import gzip
import time
import re
import json
import requests
import xml.etree.ElementTree as ET

from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup

from news_terminal.record import Record
from news_terminal.store.raw import RAW_DIR, save_raw

HEADERS = {"User-Agent": "news-terminal sec@jorgecarbajal.dev"}
FEED_URL = "https://www.sec.gov/cgi-bin/browse-edgar"
FEED_PARAMS = {"action": "getcurrent", "type": "8-K", "owner": "include", "count": 100, "output": "atom"}
ARCHIVES = "https://www.sec.gov/Archives/edgar/data"
TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
DAILY_URL = "https://www.sec.gov/Archives/edgar/daily-index"

EDGAR_DIR = RAW_DIR / "edgar"
FORMS = {"8-K", "8-K/A"}
ATOM = "{http://www.w3.org/2005/Atom}"
NY = ZoneInfo("America/New_York")
PAUSE = 0.2

ITEM_NAMES = {
    "1.01": "Material Agreement",
    "1.02": "Agreement Terminated",
    "1.03": "Bankruptcy",
    "1.04": "Mine Safety",
    "1.05": "Cybersecurity Incident",
    "2.01": "Acquisition or Sale Completed",
    "2.02": "Results of Operations",
    "2.03": "New Debt",
    "2.04": "Debt Accelerated",
    "2.05": "Exit or Restructuring Costs",
    "2.06": "Impairment",
    "3.01": "Delisting Notice",
    "3.02": "Unregistered Share Sale",
    "3.03": "Shareholder Rights Changed",
    "4.01": "Auditor Change",
    "4.02": "Past Financials Unreliable",
    "5.01": "Change in Control",
    "5.02": "Officer/Director Change",
    "5.03": "Bylaws or Fiscal Year Change",
    "5.04": "Benefit Plan Trading Halt",
    "5.05": "Code of Ethics Change",
    "5.06": "Shell Status Change",
    "5.07": "Shareholder Vote",
    "5.08": "Director Nominations",
    "6.01": "ABS Information",
    "6.02": "ABS Servicer Change",
    "6.03": "ABS Credit Support Change",
    "6.04": "ABS Missed Distribution",
    "6.05": "ABS Disclosure Update",
    "7.01": "Reg FD Disclosure",
    "8.01": "Other Events",
    "9.01": "Exhibits",
}


def get(url: str, params: dict | None = None) -> bytes:
    """
    download one SEC url with our User-Agent, raise on an HTTP error, then pause to stay under SEC's rate limit
    """
    resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    time.sleep(PAUSE)
    return resp.content


def save_gz(path: Path, data: bytes) -> None:
    """
    save bytes gzipped at path (the path should end in .gz)
    """
    save_raw(path, gzip.compress(data))


def read_gz(path: Path) -> bytes:
    """
    read a gzipped raw file back into its original bytes
    """
    return gzip.decompress(path.read_bytes())


def fetch_file(url: str, path: Path) -> bytes:
    """
    return one file's bytes, downloading and saving it gzipped only the first time
    """
    if path.exists():
        return read_gz(path)
    data = get(url)
    save_gz(path, data)
    return data


def fetch_feed(start: int = 0) -> bytes:
    """
    download one page of the latest 8-K filings feed, save a gzipped copy only when its entries changed, and return the XML bytes
    """
    data = get(FEED_URL, FEED_PARAMS | {"start": start})
    folder = EDGAR_DIR / "feed"
    saved = sorted(folder.glob(f"*_{start}.xml.gz"))

    entries = data.split(b"<entry>", 1)[-1]
    if not saved or read_gz(saved[-1]).split(b"<entry>", 1)[-1] != entries:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        save_gz(folder / f"{stamp}_{start}.xml.gz", data)
    return data


def parse_feed(xml: bytes) -> list[dict]:
    """
    turn one feed page into a list of dicts, one per entry, keeping only 8-K and 8-K/A
    """
    items = []
    for entry in ET.fromstring(xml).iter(ATOM + "entry"):
        form = entry.find(ATOM + "category").get("term")
        if form not in FORMS:
            continue
        url = entry.find(ATOM + "link").get("href")
        items.append({
            "accession": entry.find(ATOM + "id").text.split("=")[-1],
            "cik": url.split("/")[-3],
            "form": form,
            "url": url,
        })
    return items


def filing_folder(cik: str, accession: str) -> str:
    """
    the url of one filing's folder on SEC, e.g. .../data/1124804/000162828026079794
    """
    return f"{ARCHIVES}/{int(cik)}/{accession.replace('-', '')}"


def parse_header(text: str) -> dict:
    """
    read a filing's header file: acceptance time in UTC, form, item codes, and each filer's name, CIK and industry (SIC) code
    """
    stamp = re.search(r"<ACCEPTANCE-DATETIME>(\d{14})", text).group(1)
    accepted = datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=NY)
    return {
        "accepted_at": accepted.astimezone(timezone.utc),
        "form": re.search(r"<TYPE>(.+)", text).group(1).strip(),
        "items": re.findall(r"<ITEMS>(.+)", text),
        "names": re.findall(r"<CONFORMED-NAME>(.+)", text),
        "ciks": re.findall(r"<CIK>(\d+)", text),
        "sics": re.findall(r"<ASSIGNED-SIC>(\d+)", text),
    }


def parse_index(html: bytes) -> list[str]:
    """
    read a filing's -index.htm page and return the file names of the main 8-K and each EX-99 exhibit, in page order
    """
    names = []
    for row in BeautifulSoup(html, "html.parser").find("table", class_="tableFile").find_all("tr"):
        cells = row.find_all("td")
        if len(cells) < 4 or not cells[2].a:
            continue
        doc_type = cells[3].get_text(strip=True)
        if doc_type in FORMS or doc_type.startswith("EX-99"):
            names.append(cells[2].a["href"].split("/")[-1])
    return names


def html_to_text(html: bytes) -> str:
    """
    turn one document's HTML into plain text: body only, hidden XBRL data removed, one line per paragraph or table row
    """
    soup = BeautifulSoup(html, "html.parser")

    for tag in soup.find_all(["ix:header", "script", "style"]):
        tag.decompose()
    for tag in soup.find_all(["p", "div", "br", "tr", "li"]):
        tag.insert_after("\n")
    for tag in soup.find_all("td"):
        tag.insert_after(" ")

    root = soup.body
    if root is None:
        root = soup
    text = root.get_text()

    lines = []
    for line in text.splitlines():
        words = line.split()
        if words:
            lines.append(" ".join(words))
    return "\n".join(lines)


def load_tickers() -> dict[int, list[str]]:
    """
    SEC's CIK-to-tickers list, downloaded once per day (UTC) and read from disk after that
    """
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    data = fetch_file(TICKERS_URL, EDGAR_DIR / "tickers" / f"{day}.json.gz")

    tickers = {}
    for cik, name, ticker, exchange in json.loads(data)["data"]:
        if cik not in tickers:
            tickers[cik] = []
        tickers[cik].append(ticker)
    return tickers


def fetch_daily(day: date) -> bytes:
    """
    one day's list of every filing (form.YYYYMMDD.idx), downloaded once and read from disk after that
    """
    quarter = (day.month - 1) // 3 + 1
    url = f"{DAILY_URL}/{day.year}/QTR{quarter}/form.{day:%Y%m%d}.idx"
    return fetch_file(url, EDGAR_DIR / "daily" / f"{day:%Y%m%d}.idx.gz")    


def parse_daily(data:bytes) -> dict[str, str]:
    """
    read one day's filing list and return {accession number: CIK} for every 8-K and 8-K/A (joint filings once)
    """
    filings = {}
    for line in data.decode("utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[0] not in FORMS:
            continue
        accession = parts[-1].split("/")[-1].removesuffix(".txt")
        if accession not in filings:
            filings[accession] = parts[-3]
    return filings


def to_record(header: dict, accession: str, body: str, tickers: dict[int, list[str]]) -> Record:
    """
    turn one filing's parsed header and body into a Record, tagged with its item codes, industry codes and amendment flag
    """
    # item names for the headline, e.g. ["Results of Operations", "Exhibits"]
    names = []
    for item in header["items"]:
        names.append(ITEM_NAMES.get(item, item))

    company = header["names"][0]
    if names:
        headline = company + ": " + "; ".join(names)
    else:
        headline = company + ": " + header["form"]

    # tags: edgar, one per item code, one per distinct industry code, and amend for 8-K/A
    tags = ["edgar"]
    for item in header["items"]:
        tags.append("8k:" + item)
    for sic in header["sics"]:
        if "sic:" + sic not in tags:
            tags.append("sic:" + sic)
    if header["form"] == "8-K/A":
        tags.append("8k:amend")

    # tickers of every filer (joint filings have more than one)
    filing_tickers = []
    for cik in header["ciks"]:
        filing_tickers += tickers.get(int(cik), [])

    folder = filing_folder(header["ciks"][0], accession)
    url = folder + "/" + accession + "-index.htm"

    return Record(
        source="edgar_8k",
        source_id=accession,
        url=url,
        headline=headline,
        published_at=header["accepted_at"],
        collected_at=datetime.now(timezone.utc),
        body=body,
        tickers=filing_tickers,
        tags=tags,
    )


def collect(cik: str, accession: str, tickers: dict[int, list[str]]) -> Record:
    """
    fetch one filing's header, index page and documents (each saved once, gzipped) and return its Record
    """
    folder = filing_folder(cik, accession)
    raw = EDGAR_DIR / "filings" / accession

    header = parse_header(fetch_file(f"{folder}/{accession}.hdr.sgml", raw / "header.sgml.gz").decode("utf-8", errors="replace"))
    names = parse_index(fetch_file(f"{folder}/{accession}-index.htm", raw / "index.htm.gz"))

    texts = []
    for name in names:
        texts.append(html_to_text(fetch_file(f"{folder}/{name}", raw / f"{name}.gz")))
    return to_record(header, accession, "\n\n".join(texts), tickers)