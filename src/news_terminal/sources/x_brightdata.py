"""X adapter: full post records from Bright Data's X posts scraper, for the post links our crawler found.
Input: post links and BRIGHT_API_KEY from .env; output: gzipped raw JSON under data/raw/x/records/ and a Record for each post."""
import gzip
import html
import json
import os
import re
import time
import requests

from datetime import datetime, timezone

from dotenv import load_dotenv

from news_terminal.record import Record
from news_terminal.store.raw import RAW_DIR, save_raw

load_dotenv()

API_URL = "https://api.brightdata.com/datasets/v3/"
DATASET_ID = "gd_lwxkxvnf1cynvib9co"
RECORDS_DIR = RAW_DIR / "x" / "records"
HEADERS = {"Authorization": f"Bearer {os.getenv('BRIGHT_API_KEY')}"}


def trigger(links: list[str]) -> str:
    """Sends the post links to Bright Data as one collection job; returns the job's snapshot ID."""
    resp = requests.post(API_URL + "trigger", params={"dataset_id": DATASET_ID, "include_errors": "true"},
                         headers=HEADERS, json=[{"url": link} for link in links], timeout=60)
    resp.raise_for_status()
    return resp.json()["snapshot_id"]


def download(snapshot_id: str) -> list[dict]:
    """Waits for a Bright Data job to finish, saves its result gzipped and returns the posts (error rows included)."""
    for _ in range(20):
        time.sleep(15)
        status = requests.get(API_URL + "progress/" + snapshot_id, headers=HEADERS, timeout=60).json()["status"]
        if status == "ready":
            break
        if status == "failed":
            raise RuntimeError("Bright Data job failed: " + snapshot_id)
    else:
        raise TimeoutError("Bright Data job not ready after 5 minutes: " + snapshot_id)
    resp = requests.get(API_URL + "snapshot/" + snapshot_id, params={"format": "json"}, headers=HEADERS, timeout=120)
    resp.raise_for_status()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    save_raw(RECORDS_DIR / f"{stamp}_{snapshot_id}.json.gz", gzip.compress(resp.content))
    return json.loads(resp.content)


def to_record(post: dict) -> Record:
    """Turns one Bright Data post into a Record: first line as headline, full text plus any quoted post (long ones arrive cut off) as body, cashtags as tickers."""
    text = html.unescape(post.get("description") or "")
    quoted = post.get("quoted_post") or {}
    if quoted.get("description"):
        text = f"{text}\n\nQuoting @{quoted['profile_id']}: {html.unescape(quoted['description'])}".strip()
    if not text.strip():
        text = "[video]" if post.get("videos") else "[image]" if post.get("photos") else ""
    handle = post["user_posted"]
    return Record(
        source="x",
        source_id=post["id"],
        url=post["url"],
        headline=text.split("\n")[0],
        published_at=datetime.fromisoformat(post["date_posted"]),
        collected_at=datetime.fromisoformat(post["timestamp"]),
        body=text,
        author=handle,
        tickers=sorted(set(re.findall(r"\$([A-Z]{1,5})\b", text))),
        tags=["x", "x:" + handle.lower()],
    )