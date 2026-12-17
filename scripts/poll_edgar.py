"""One polling pass for SEC EDGAR 8-Ks: read the latest-filings feed until a saved filing, then collect and save every new one.
Input: EDGAR (live) and the articles table (filings already saved); output: new rows in articles."""
import requests

from news_terminal.store import db
from news_terminal.sources import edgar

VERSION = "edgar_v1"
SOURCE = "edgar_8k"
MAX_PAGES = 10

conn = db.connect()
seen = db.saved_ids(conn, SOURCE, VERSION)
tickers = edgar.load_tickers()

new = {}
for page in range(MAX_PAGES):
    try:
        items = edgar.parse_feed(edgar.fetch_feed(page*100))
    except requests.RequestException as err:
        print("WARNING feed failed:", err)
        break

    for item in items:
        if item["accession"] not in seen and item["accession"] not in new:
            new[item["accession"]] = item

    if not items or any(item["accession"] in seen for item in items):
        break

for accession, item in new.items():
    try:
        record = edgar.collect(item["cik"], accession, tickers)
    except requests.RequestException as err:
        print("WARNING filing failed:", item["url"], err)
        continue
    if record.body == "":
        print("WARNING empty body:", item["url"])
    if db.insert_record(conn, record, VERSION):
        print("saved:", record.headline)
    conn.commit()

conn.close()