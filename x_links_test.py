"""One-off test: open an X profile in a logged-in headless browser, save the page, and print each post's link and time.
Input: a handle, plus X_AUTH_TOKEN and X_CT0 from .env (first run) or data/state/x_cookies.json (later runs); output: raw HTML under data/raw/x/timeline/ and the links printed."""
import os
import json

from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

from news_terminal.store.raw import RAW_DIR, save_raw

load_dotenv()

HANDLE = "DeItaone"
COOKIES_FILE = Path("data/state/x_cookies.json")


def load_cookies() -> list[dict]:
    """Returns the cookies to start the browser with: the saved file from the last run if there is one, otherwise auth_token and ct0 from .env."""
    if COOKIES_FILE.exists():
        return json.loads(COOKIES_FILE.read_text())
    return [
        {"name": "auth_token", "value": os.getenv("X_AUTH_TOKEN"), "domain": ".x.com", "path": "/", "secure": True, "httpOnly": True},
        {"name": "ct0", "value": os.getenv("X_CT0"), "domain": ".x.com", "path": "/", "secure": True},
    ]


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        viewport={"width": 1280, "height": 2000},
    )
    context.add_cookies(load_cookies())
    page = context.new_page()
    page.goto(f"https://x.com/{HANDLE}", wait_until="domcontentloaded")
    page.wait_for_selector('article[data-testid="tweet"]', timeout=30_000)