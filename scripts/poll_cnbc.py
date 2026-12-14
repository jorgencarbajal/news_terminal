import time
import requests

from news_terminal.store import db
from news_terminal.sources import cnbc

VERSION = "cnbc_v1"
KEEP = ("cnbcnewsstory", "wirestory")
conn = db.connect()

items = {}
sections = {}

for name, url in cnbc.FEEDS.items():
    try:
        feed_items = cnbc.parse_feed(cnbc.fetch_feed(name, url))
    except requests.RequestException as e:
        print("WARNING feed failed:", name, e)
        continue

    for item in feed_items:
        if item["sponsored"] or item["type"] not in KEEP:
            continue
        items[item["guid"]] = item
        sections.setdefault(item["guid"], []).append(name)

    time.sleep(1)

for guid, item in items.items():
    record = cnbc.to_record(item, sections[guid])
    if db.insert_or_merge_tags(conn, record, VERSION):
        print("saved:", record.headline)

conn.commit()
conn.close()