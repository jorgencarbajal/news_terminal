"""Morning gap check for SEC EDGAR 8-Ks: compare the last DAYS daily filing lists with the saved filings and collect any that are missing.
Input: EDGAR's daily lists (form.YYYYMMDD.idx) and the articles table; output: new rows in articles for filings the poller missed."""
import requests
from datetime import datetime, timedelta

from news_terminal.store import db
from news_terminal.sources import edgar

VERSION = "edgar_v1"
SOURCE = "edgar_8k"
DAYS = 7

conn = db.connect()
seen = db.saved_ids(conn, SOURCE, VERSION)
tickers = edgar.load_tickers()

today = datetime.now(edgar.NY).date()

for back in range(1, DAYS+1):
    day = today - timedelta(days=back)
    if day.weekday() >= 5:
        continue
    try:
        filings = edgar.parse_daily(edgar.fetch_daily(day))
    except requests.RequestException as err:
        print("no daily list for", day, err)
        continue
    missing = [accession for accession in filings if accession not in seen]
    print(f"{day}: {len(filings)} filings, {len(missing)} missing")

    for accession in missing:
        try:
            record = edgar.collect(filings[accession], accession, tickers)
        except requests.RequestException as err:
            print("WARNING filing failed:", accession, err)
            continue

        if record.body == "":
            print("WARNING empty body:", record.url)
        if db.insert_record(conn, record, VERSION):
            print("saved:", record.headline)
        conn.commit()

conn.close()