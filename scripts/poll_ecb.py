"""One polling pass for the ECB: fetch the feed, then fetch, parse and save every item not saved yet.
Input: the ECB press feed (live) and the articles table; output: new rows in articles."""
import time
import xml.etree.ElementTree as ET

import requests

from news_terminal.sources import ecb
from news_terminal.store import db

VERSION = "ecb_v1"

try:
    items = ecb.parse_feed(ecb.fetch_feed())
except (requests.RequestException, ET.ParseError) as e:
    print("WARNING feed failed:", e)
    raise SystemExit

conn = db.connect()
seen = db.saved_ids(conn, "ecb", VERSION)

for item in items:
    if item["id"] in seen:
        continue
    try:
        body = ecb.parse_page(ecb.fetch_page(item))
    except requests.RequestException as e:
        print("WARNING page failed:", item["link"], e)
        continue
    if body == "":
        print("WARNING empty body:", item["link"])
    if db.insert_record(conn, ecb.to_record(item, body), VERSION):
        print("saved:", item["title"])
    conn.commit()
    time.sleep(1)

conn.close()