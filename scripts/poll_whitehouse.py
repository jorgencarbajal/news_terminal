import time
import requests

from news_terminal.store import db
from news_terminal.sources import whitehouse as wh

VERSION = "whitehouse_v1"

conn = db.connect()
items = {}

for name, url in wh.FEEDS.items():
    try:
        feed_items = wh.parse_feed(wh.fetch_feed(name, url))
    except requests.RequestException as e:
        print("WARNING feed failed:", name, e)
        continue

    for item in feed_items:
        if item["title"].startswith("Press Briefing"):
            continue
        items[item["guid"]] = item

    time.sleep(1)

for item in items.values():
    record = wh.to_record(item)
    if record.body == "":
        print("WARNING empty body:", record.url)
    if db.insert_record(conn, record, VERSION):
        print("saved:", record.headline)

conn.commit()
conn.close()