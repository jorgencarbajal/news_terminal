"""One polling pass for the BoJ: fetch the English feed (monetary policy items) and this year's speeches table, then fetch, parse and save every item not saved yet.
Input: the BoJ feed and speeches page (live) and the articles table; output: new rows in articles."""
import time
import xml.etree.ElementTree as ET
from datetime import datetime

import requests

from news_terminal.sources import boj
from news_terminal.store import db

VERSION = "boj_v1"

items = []
try:
    items += boj.parse_feed(boj.fetch_feed())
except (requests.RequestException, ET.ParseError) as e:
    print("WARNING feed failed:", e)

# this year's table, plus last year's in January (a late-December speech can be posted after New Year)
now = datetime.now(boj.TOKYO)
years = [now.year - 1, now.year] if now.month == 1 else [now.year]
for year in years:
    try:
        items += boj.parse_speeches(boj.fetch_speeches(year))
    except requests.RequestException as e:
        print("WARNING speeches failed:", year, e)
    time.sleep(1)

conn = db.connect()
seen = db.saved_ids(conn, "boj", VERSION)

for item in items:
    if item["id"] in seen:
        continue
    try:
        body = boj.parse_item(boj.fetch_item(item))
    except requests.RequestException as e:
        print("WARNING item failed:", item["link"], e)
        continue
    if body == "":
        print("WARNING empty body:", item["link"])
    if db.insert_record(conn, boj.to_record(item, body), VERSION):
        print("saved:", item["title"])
    conn.commit()
    seen.add(item["id"])
    time.sleep(1)

conn.close()
