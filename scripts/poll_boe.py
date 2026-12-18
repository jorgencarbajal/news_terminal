"""One polling pass for the BoE: fetch the news, speeches and publications feeds, then fetch, parse and save every kept item not saved yet.
Input: the BoE RSS feeds (live) and the articles table; output: new rows in articles."""
import time
import xml.etree.ElementTree as ET

import requests

from news_terminal.sources import boe
from news_terminal.store import db

VERSION = "boe_v1"

conn = db.connect()
seen = db.saved_ids(conn, "boe", VERSION)

for name, url in boe.FEEDS.items():
    try:
        items = boe.parse_feed(boe.fetch_feed(name, url))
    except (requests.RequestException, ET.ParseError) as e:
        print("WARNING feed failed:", name, e)
        continue

    for item in items:
        if item["id"] in seen or not boe.keep(item, name):
            continue
        try:
            body = boe.parse_page(boe.fetch_page(item))
        except requests.RequestException as e:
            print("WARNING page failed:", item["link"], e)
            continue
        if body == "":
            print("WARNING empty body:", item["link"])
        if db.insert_record(conn, boe.to_record(item, body), VERSION):
            print("saved:", item["title"])
        conn.commit()
        seen.add(item["id"])
        time.sleep(1)

    time.sleep(1)

conn.close()
