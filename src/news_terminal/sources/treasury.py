"""Treasury adapter: auction results from TreasuryDirect's JSON service and the daily par yield curve from home.treasury.gov.
Input: the auctions and yield-curve URLs; output: raw JSON/XML saved under data/raw/treasury/, auction dicts for the auctions table and (date, series, value) rows for observations."""
import json
import requests
import xml.etree.ElementTree as ET

from datetime import date, datetime, timezone
from pathlib import Path

from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR, save_raw

AUCTIONS_URL = "https://www.treasurydirect.gov/TA_WS/securities/auctioned?format=json&days=7"
YIELD_CURVE_URL = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
                   "?data=daily_treasury_yield_curve&field_tdr_date_value_month={month}")
TREASURY_DIR = RAW_DIR / "treasury"


def fetch(url: str, folder: Path, ext: str) -> bytes:
    """
    downloads url, saves a raw copy in folder (ending in ext) only when it changed since the last save, and returns the bytes
    """
    resp = requests.get(url, headers=rss.HEADERS, timeout=30)
    resp.raise_for_status()
    saved = sorted(folder.glob(f"*.{ext}"))
    if not saved or saved[-1].read_bytes() != resp.content:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        save_raw(folder / f"{stamp}.{ext}", resp.content)
    return resp.content


def number(text: str) -> float | None:
    """
    turn one of TreasuryDirect's text numbers into a float, or None when it's empty
    """
    return float(text) if text else None


def parse_auctions(data: bytes) -> list[dict]:
    """
    turn the auctions JSON into one dict per auction with results (bid-to-cover filled in), with the auctions table's columns plus the full record as raw
    """
    auctions = []
    for r in json.loads(data):
        if not r["bidToCoverRatio"]:
            continue
        auctions.append({
            "cusip": r["cusip"],
            "auction_date": date.fromisoformat(r["competitiveAuctionCloseDate"][:10]),
            "issue_date": date.fromisoformat(r["issueDate"][:10]) if r["issueDate"] else None,
            "security_type": r["securityType"],
            "security_term": r["securityTerm"],
            "offering_amount": number(r["offeringAmount"]),
            "high_yield": number(r["highYield"]),
            "high_rate": number(r["highRate"]),
            "investment_rate": number(r["investmentRate"]),
            "bid_to_cover": number(r["bidToCoverRatio"]),
            "dealers_awarded": number(r["primaryDealersCompetitiveParAwarded"]),
            "indirect_awarded": number(r["indirectBiddersCompetitiveParAwarded"]),
            "direct_awarded": number(r["directBiddersCompetitiveParAwarded"]),
            "soma_awarded": number(r["somaNoncompetitiveParAwarded"]),
            "raw": r,
        })
    return auctions


M = "{http://schemas.microsoft.com/ado/2007/08/dataservices/metadata}"
D = "{http://schemas.microsoft.com/ado/2007/08/dataservices}"


def parse_yield_curve(xml: bytes) -> list[tuple[date, str, float | None]]:
    """
    turn a month of the par yield curve into (date, series, value) rows, one per maturity per day (series = Treasury's column name, e.g. BC_10YEAR)
    """
    rows = []
    for props in ET.fromstring(xml).iter(M + "properties"):
        day = date.fromisoformat(props.findtext(D + "NEW_DATE")[:10])
        for field in props:
            name = field.tag.replace(D, "")
            if name.startswith("BC_") and not name.endswith("DISPLAY"):
                rows.append((day, name, number(field.text)))
    return rows