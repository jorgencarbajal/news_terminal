"""X link crawler: a logged-in headless Chrome that reads an account's timeline for post links.
Input: handles, plus X_AUTH_TOKEN and X_CT0 from .env (first run) or data/state/x_cookies.json (later runs); output: gzipped timeline pages under data/raw/x/timeline/<handle>/ and (link, time) pairs."""
import gzip
import json
import os
import random

from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup
from dotenv import load_dotenv

from news_terminal.store.raw import RAW_DIR, save_raw

load_dotenv()

COOKIES_FILE = Path("data/state/x_cookies.json")
TIMELINE_DIR = RAW_DIR / "x" / "timeline"
MAX_SCROLLS = 60        # enough to catch up after a day or so offline; it stops sooner once it reaches saved posts
FIRST_RUN_SCROLLS = 5   # for an account with nothing saved yet


def load_cookies() -> list[dict]:
    """Returns the cookies to start the browser with: the saved file from the last run if there is one, otherwise auth_token and ct0 from .env."""
    if COOKIES_FILE.exists():
        return json.loads(COOKIES_FILE.read_text())
    return [
        {"name": "auth_token", "value": os.getenv("X_AUTH_TOKEN"), "domain": ".x.com", "path": "/", "secure": True, "httpOnly": True},
        {"name": "ct0", "value": os.getenv("X_CT0"), "domain": ".x.com", "path": "/", "secure": True},
    ]


def save_cookies(context) -> None:
    """Saves the browser's current cookies (including the fresh ct0 X hands out) so the next run starts from them."""
    COOKIES_FILE.parent.mkdir(parents=True, exist_ok=True)
    COOKIES_FILE.write_text(json.dumps(context.cookies()))


def open_browser(p):
    """Starts headless Google Chrome looking like a normal US-Pacific Chrome on Windows, logged in with our cookies; returns the browser context."""
    browser = p.chromium.launch(channel="chrome", headless=True)
    chrome = browser.version.split(".")[0]
    context = browser.new_context(
        user_agent=f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{chrome}.0.0.0 Safari/537.36",
        viewport={"width": 1280, "height": 2000},
        locale="en-US",
        timezone_id="America/Los_Angeles",
    )
    context.add_cookies(load_cookies())
    return context


def parse_links(html: str, handle: str) -> list[tuple[str, str]]:
    """Returns (post link, post time) for each of the account's own posts on a timeline page, skipping ads, the pinned post and reposts."""
    soup = BeautifulSoup(html, "html.parser")
    links = []
    # for article in soup.select('article[data-testid="tweet"]'):
    #     time = article.find("time")
    #     if time is None:
    #         continue
    #     if article.select_one('[data-testid="socialContext"]'):   # "Pinned" or "... reposted"
    #         continue
    #     href = time.find_parent("a")["href"]
    #     if href.split("/")[1].lower() != handle.lower():
    #         continue
    #     links.append(("https://x.com" + href, time["datetime"]))
# v2: X's new layout (2026-12-31); comment out the old loop above this
    for article in soup.select('div[role="article"][data-href]'):
        if article.select_one('[id$="-social"]'):   # "Pinned" or "... reposted"
            continue
        href = article["data-href"]
        if href.split("/")[1].lower() != handle.lower():
            continue
        ms = (int(href.split("/")[-1]) >> 22) + 1288834974657   # the post ID contains its  time
        links.append(("https://x.com" + href, datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()))
    
    return links


def reached_saved(links: list[tuple[str, str]], newest_id: int | None) -> bool:
    """True once the last 3 posts on a page are all ones we already have; one isn't enough, since a thread can show an old post above a new one."""
    ids = [int(link.split("/")[-1]) for link, posted in links]
    return newest_id is not None and len(ids) >= 3 and max(ids[-3:]) <= newest_id


def fetch_links(page, handle: str, newest_id: int | None) -> tuple[list[tuple[str, str]], bool]:
    """Opens an account's timeline and scrolls until it reaches posts we already have (IDs <= newest_id) or runs out of scrolls, saving each page gzipped.
    Returns the new (link, time) pairs and whether that overlap was reached (False = possible gap)."""
    page.goto(f"https://x.com/{handle}", wait_until="domcontentloaded")
    try:
        # v1: page.wait_for_selector('article[data-testid="tweet"]', timeout=30_000)
        # v2: X's new layout (2026-12-31)
        page.wait_for_selector('div[role="article"][data-href]', timeout=30_000)
    except Exception:
        page.screenshot(path=f"data/state/x_fail_{handle}.png", full_page=True)
        raise
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    found = {}
    reached = False
    for i in range((FIRST_RUN_SCROLLS if newest_id is None else MAX_SCROLLS) + 1):
        html = page.content()
        save_raw(TIMELINE_DIR / handle / f"{stamp}_{i}.html.gz", gzip.compress(html.encode("utf-8")))
        links = parse_links(html, handle)
        found.update(links)
        if reached_saved(links, newest_id):
            reached = True
            break
        page.mouse.wheel(0, random.randint(2000, 3500))
        page.wait_for_timeout(random.randint(1_500, 4_000))

    if newest_id is None:
        reached = True

    new = [(link, posted) for link, posted in found.items() if newest_id is None or int(link.split("/")[-1]) > newest_id]
    
    return new, reached