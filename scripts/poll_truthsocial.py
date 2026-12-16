import requests

from news_terminal.store import db
from news_terminal.sources import truthsocial as ts

VERSION = "truthsocial_v1"

try:
    items = ts.parse_feed(ts.fetch_feed())
except requests.RequestException as e:
    print("WARNING feed failed:", e)
    raise SystemExit

conn = db.connect()

for item in items:
    record = ts.to_record(item)
    if db.insert_record(conn, record, VERSION):
        print("saved:", record.headline)

conn.commit()
conn.close()