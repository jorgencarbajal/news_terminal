"""Shared RSS helper: downloads a feed and saves a raw copy only when it changed.
Input: a feed URL and the folder for its raw copies; output: the feed's bytes."""
from datetime import datetime, timezone
from pathlib import Path

import requests

from news_terminal.store.raw import save_raw

HEADERS = {"User-Agent": "news-terminal/0.1 (personal project)"}


def fetch_feed(url: str, folder: Path) -> bytes:
    """
    downloads one feed, saves a raw copy in folder only when it changed since the last save, and returns the XML bytes
    """
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()

    saved = sorted(folder.glob("*.xml"))

    if not saved or saved[-1].read_bytes() != resp.content:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        save_raw(folder / f"{stamp}.xml", resp.content)
    return resp.content

