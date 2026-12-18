"""One polling pass for USTR: fetch the feed and save every item not saved yet.
Input: ustr.gov's RSS feed (live) and the articles table; output: new rows in articles."""
import requests

from news_terminal.store import db
from news_terminal.sources import ustr

VERSION = "ustr_v1"

try:
    items = ustr.parse_feed(ustr.fetch_feed())
except requests.RequestException as e:
    print("WARNING feed failed:", e)
    raise SystemExit

conn = db.connect()

for item in items:
    record = ustr.to_record(item)
    if record.body == "":
        print("WARNING empty body:", record.url)
    if db.insert_record(conn, record, VERSION):
        print("saved:", record.headline)

conn.commit()
conn.close()