"""One polling pass for X: crawl each account's timeline for new post links, collect them through Bright Data and save the new posts.
Input: HANDLES, the logged-in crawler and Bright Data; output: new rows in articles, plus a line in data/state/x_gaps.txt for each possible gap."""
import random

from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

from news_terminal.sources import x_brightdata, x_crawler
from news_terminal.store import db

VERSION = "x_v1"
# v1: HANDLES = ["DeItaone", "NickTimiraos"]
# v2: the 14 trial accounts (picked 2026-12-21, about 370 posts a day)
HANDLES = [
    "financialjuice",   # headlines
    "LiveSquawk",       # headlines
    "DeItaone",         # headlines
    "ReutersBiz",       # business news
    "NickTimiraos",     # Fed reporter
    "BobEUnlimited",    # economy and markets
    "elerianm",         # economy and markets
    "WarrenPies",       # S&P 500 and the Fed
    "RyanDetrick",      # stock market stats
    "sentimentrader",   # market statistics
    "jukan05",          # chips and AI
    "JavierBlas",       # oil and commodities
    "Brad_Setser",      # trade and the dollar
    "josh_wingrove",    # White House
]
GAPS_FILE = Path("data/state/x_gaps.txt")

conn = db.connect()
links = []
failed = []

with sync_playwright() as p:
    context = x_crawler.open_browser(p)
    page = context.new_page()
    random.shuffle(HANDLES)
    for handle in HANDLES:
        try:
            new, reached = x_crawler.fetch_links(page, handle, db.newest_x_id(conn, handle))
        except Exception as e:
            print("WARNING crawl failed:", handle, e)
            failed.append(handle)
            continue
        print(handle, len(new), "new links")
        links += [link for link, posted in new]
        if not reached:
            print("WARNING possible gap:", handle)
            GAPS_FILE.parent.mkdir(parents=True, exist_ok=True)
            with GAPS_FILE.open("a") as f:
                f.write(f"{datetime.now(timezone.utc).isoformat()} {handle}\n")
        page.wait_for_timeout(random.randint(3_000, 9_000))
    x_crawler.save_cookies(context)

if links:
    for post in x_brightdata.download(x_brightdata.trigger(links)):
        if "error" in post:
            print("WARNING Bright Data error:", post.get("input"), post["error"])
            continue
        record = x_brightdata.to_record(post)
        if db.insert_record(conn, record, VERSION):
            print("saved:", record.headline)
    conn.commit()
conn.close()

if failed:
    raise SystemExit(1)