"""Alpaca adapter: 30-minute and daily price bars for every US-listed stock and ETF, plus corporate actions (splits, dividends, mergers), from Alpaca's free API.
Input: ALPACA_API_KEY and ALPACA_API_SECRET from .env; output: gzipped raw JSON under data/raw/alpaca/ and rows for the prices and corporate_actions tables."""
import gzip
import json
import os
import time
import requests

from zoneinfo import ZoneInfo
from datetime import date, datetime, timezone
from pathlib import Path

from news_terminal.store.raw import RAW_DIR, save_raw

ASSETS_URL = "https://paper-api.alpaca.markets/v2/assets"
BARS_URL = "https://data.alpaca.markets/v2/stocks/bars"
ACTIONS_URL = "https://data.alpaca.markets/v1/corporate-actions"
CALENDAR_URL = "https://paper-api.alpaca.markets/v2/calendar"
ALPACA_DIR = RAW_DIR / "alpaca"
CHUNK = 500
NY = ZoneInfo("America/New_York")


def fetch_page(url: str, params: dict) -> bytes:
    """
    makes one request to Alpaca with our keys, waiting 0.3 s first to stay under their limit of 200 a minute, and returns the raw bytes
    """
    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"], "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
    time.sleep(0.3)
    resp = requests.get(url, params=params, headers=headers, timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"Alpaca {url} answered, {resp.status_code}")
    return resp.content


def fetch_exchanges(today: date) -> dict[str, str]:
    """
    returns the exchange of every active stock and ETF, e.g. {"AAPL": "NASDAQ"}; downloads Alpaca's list once a day and reuses the saved copy after that
    """
    path = ALPACA_DIR / "symbols" / f"{today.isoformat()}.json.gz"
    if not path.exists():
        save_raw(path, gzip.compress(fetch_page(ASSETS_URL, {"status": "active", "asset_class": "us_equity"})))
    assets = json.loads(gzip.decompress(path.read_bytes()))
    return {a["symbol"]: a["exchange"] for a in assets}


def fetch_symbols(today: date) -> list[str]:
    """
    returns every active US-listed stock and ETF symbol, leaving out OTC ones
    """
    return sorted(symbol for symbol, exchange in fetch_exchanges(today).items() if exchange != "OTC")


def fetch_bars(symbols: list[str], timeframe: str, start: datetime, end: datetime) -> bytes:
    """
    downloads the price bars between start and end for all symbols, 500 at a time, saves the replies in one gzipped file and returns them, one page per line
    """
    pages = []
    for i in range(0, len(symbols), CHUNK):
        params = {"symbols": ",".join(symbols[i:i + CHUNK]), "timeframe": timeframe, "start": start.isoformat(), "end": end.isoformat(),
                  "feed": "sip", "adjustment": "raw", "limit": 10000}
        while True:
            pages.append(fetch_page(BARS_URL, params))
            params["page_token"] = json.loads(pages[-1])["next_page_token"]
            if not params["page_token"]:
                break
    data = b"\n".join(pages)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    save_raw(ALPACA_DIR / timeframe / f"{stamp}.json.gz", gzip.compress(data))
    return data


def parse_bars(data: bytes) -> list[tuple]:
    """
    turns the saved pages into one (symbol, start_at, open, high, low, close, volume, trades, vwap) row per bar
    """
    rows = []
    for page in data.split(b"\n"):
        for symbol, bars in json.loads(page)["bars"].items():
            for b in bars:
                rows.append((symbol, datetime.fromisoformat(b["t"]), b["o"], b["h"], b["l"], b["c"], b["v"], b["n"], b["vw"]))
    return rows


def fetch_actions(start: date, end: date) -> bytes:
    """
    downloads every corporate action processed between start and end, saves the replies in one gzipped file and returns them, one page per line
    """
    pages = []
    params = {"start": start.isoformat(), "end": end.isoformat(), "limit": 1000}

    while True:
        pages.append(fetch_page(ACTIONS_URL, params))
        params["page_token"] = json.loads(pages[-1])["next_page_token"]

        if not params["page_token"]:
            break

    data = b"\n".join(pages)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    save_raw(ALPACA_DIR / "actions" / f"{stamp}.json.gz", gzip.compress(data))
    
    return data


def parse_actions(data: bytes) -> list[dict]:
    """
    turns the saved pages into one dict per corporate action; symbol is the affected stock (the one being bought in a merger, the old name in a name change)
    """
    actions = []
    for page in data.split(b"\n"):
        for action_type, events in json.loads(page)["corporate_actions"].items():
            for e in events:
                symbol = e.get("symbol") or e.get("acquiree_symbol") or e.get("old_symbol") or e.get("source_symbol")
                ex_date = date.fromisoformat(e["ex_date"]) if e.get("ex_date") else None
                actions.append({"source_id": e["id"], "action_type": action_type, "symbol": symbol, "process_date": date.fromisoformat(e["process_date"]), "ex_date": ex_date, "raw": e})

    return actions


def fetch_calendar(start: date, end: date) -> bytes:
    """
    downloads every day the market is open between start and end, with its opening and closing time, saves the reply gzipped and returns it
    """
    data = fetch_page(CALENDAR_URL, {"start": start.isoformat(), "end": end.isoformat()})
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    save_raw(ALPACA_DIR / "calendar" / f"{stamp}.json.gz", gzip.compress(data))
    return data


def parse_calendar(data: bytes) -> list[tuple]:
    """
    turns the saved reply into one (day, open_at, close_at) row per market day
    """
    rows = []
    for d in json.loads(data):
        open_at = datetime.fromisoformat(f"{d['date']}T{d['open']}").replace(tzinfo=NY)
        close_at = datetime.fromisoformat(f"{d['date']}T{d['close']}").replace(tzinfo=NY)
        rows.append((date.fromisoformat(d["date"]), open_at, close_at))
    return rows