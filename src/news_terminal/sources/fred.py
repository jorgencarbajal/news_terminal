"""FRED adapter: observations (with vintages) for a hard-coded list of series and the release calendar, from the St. Louis Fed's FRED API.
Input: series IDs and FRED_API_KEY from .env; output: gzipped raw JSON under data/raw/fred/ and (date, value, vintage) rows for observations."""
import gzip
import json
import os
import requests

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from news_terminal.sources import rss
from news_terminal.store.raw import RAW_DIR, save_raw

BASE_URL = "https://api.stlouisfed.org/fred/"
FRED_DIR = RAW_DIR / "fred"
WINDOW = timedelta(days=5 * 365)

SERIES = [
    "CPIAUCSL", "CPILFESL", "PCEPI", "PCEPILFE",                      # inflation: CPI, core CPI, PCE, core PCE
    "PAYEMS", "UNRATE", "ICSA", "JTSJOL",                             # jobs: payrolls, unemployment, weekly claims, job openings
    "GDP", "GDPC1", "RSAFS", "INDPRO",                                # growth: GDP, real GDP, retail sales, industrial production
    "UMCSENT", "T10YIE", "T5YIFR",                                    # sentiment and inflation expectations
    "DFF", "SOFR", "WALCL",                                           # Fed and money: fed funds, SOFR, Fed balance sheet
    "VIXCLS",                                                         # fear gauge: VIX
    "BAMLH0A0HYM2", "BAMLC0A0CM", "BAMLH0A1HYBB", "BAMLH0A2HYB", "BAMLH0A3HYC",  # ICE BofA spreads: high yield, investment grade, BB, B, CCC
    "MORTGAGE30US", "PERMIT", "HOUST", "HSN1F", "MSACSR",             # housing: mortgage rate, permits, starts, new home sales, months of supply
    "EXHOSLUSM495S", "HOSMEDUSM052N", "CSUSHPISA", "ACTLISCOUUS", "DRSFRMACBS",  # housing: existing home sales and price, Case-Shiller, listings, late mortgages
    "DRTSCILM", "DRTSCIS", "SUBLPDRCSN", "DRTSCLCC",                  # banks tightening: large companies, small companies, commercial property, credit cards
    "DRBLACBS", "DRCRELEXFACBS", "DRCCLACBS",                         # paid late: business loans, commercial property, credit cards
    "BAA10Y", "DCPN3M", "NFCI",                                       # credit stress: corporate bond spread, 90-day company borrowing, Chicago Fed index
    "WRESBAL", "WTREGEN", "RRPONTSYD", "IORB",                        # cash: banks' cash at the Fed, Treasury's account, reverse repo, rate paid to banks
    "DPSACBW027SBOG", "TOTBKCR", "TOTLL", "WLCFLPCL",                 # banks: deposits, loans plus bonds, loans only, discount window
]
LATEST_ONLY = {"EXHOSLUSM495S", "HOSMEDUSM052N", "NFCI"}


def fetch(endpoint: str, params: dict, folder: Path) -> bytes:
    """
    downloads one FRED endpoint with the API key, saves a gzipped raw copy in folder only when the answer changed since the last save, and returns the bytes
    """
    resp = requests.get(BASE_URL + endpoint, params={**params, "api_key": os.environ["FRED_API_KEY"], "file_type": "json"}, headers=rss.HEADERS, timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"FRED {endpoint} {params.get('series_id')} answered {resp.status_code}")
    
    saved = sorted(folder.glob("*.json.gz"))

    if not saved or gzip.decompress(saved[-1].read_bytes()) != resp.content:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        save_raw(folder / f"{stamp}.json.gz", gzip.compress(resp.content))

    return resp.content


def fetch_observations(series: str, today: date) -> bytes:
    """
    downloads one series' numbers from the last 5 years (every version, or only today's numbers for LATEST_ONLY series) and returns the raw JSON
    """
    start = (today - WINDOW).isoformat()
    params = {"series_id": series, "observation_start": start}
    if series not in LATEST_ONLY:
        params |= {"realtime_start": start, "realtime_end": "9999-12-31"}
    return fetch("series/observations", params, FRED_DIR / series)


def parse_observations(data: bytes) -> list[tuple[date, float | None, date]]:
    """
    turns one series' JSON into (obs_date, value, vintage) rows; FRED's "." (no value that day) becomes None
    """
    rows = []
    for o in json.loads(data)["observations"]:
        value = None if o["value"] == "." else float(o["value"])
        rows.append((date.fromisoformat(o["date"]), value, date.fromisoformat(o["realtime_start"])))
    return rows


def fetch_release_dates(today: date) -> bytes:
    """
    downloads FRED's release calendar for the next 30 days (dates only, no times) and returns the raw JSON
    """
    params = {"realtime_start": today.isoformat(), "realtime_end": (today + timedelta(days=30)).isoformat(),
              "include_release_dates_with_no_data": "true", "limit": 1000, "sort_order": "asc"}
    return fetch("releases/dates", params, FRED_DIR / "calendar")