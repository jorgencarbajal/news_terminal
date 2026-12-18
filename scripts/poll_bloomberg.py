"""One polling pass for Bloomberg: fetch every section feed, then save each story once with all the sections it appeared in.
Input: Bloomberg's section RSS feeds (live) and the articles table; output: new rows in articles (or new section tags on saved ones)."""
import time
import xml.etree.ElementTree as ET
import requests

from news_terminal.sources import bloomberg
from news_terminal.store import db

VERSION = "bloomberg_v1"

items = {}
sections = {}

for name, url in bloomberg.FEEDS.items():
    try:
        feed_items = bloomberg.parse_feed(bloomberg.fetch_feed(name, url))
    # v1: download errors only
    # except requests.RequestException as e:
    # v2: also skip a feed that isn't valid XML (e.g. a "robot check" page sent with status 200)
    except (requests.RequestException, ET.ParseError) as e:
        print("WARNING feed failed:", name, e)
        continue

    for item in feed_items:
        items[item["guid"]] = item
        sections.setdefault(item["guid"], []).append(name)

    time.sleep(1)

conn = db.connect()

for guid, item in items.items():
    record = bloomberg.to_record(item, sections[guid])
    if db.insert_or_merge_tags(conn, record, VERSION):
        print("saved:", record.headline)

conn.commit()
conn.close()