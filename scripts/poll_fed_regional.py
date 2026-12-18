"""One polling pass for the regional Feds (New York, Dallas, San Francisco, Richmond): fetch each bank's list, then fetch, parse and save every speech since CUTOFF not saved yet.
Input: the banks' list pages and feeds (live) and the articles table; output: new rows in articles (source fedr_<bank>)."""
import time
import xml.etree.ElementTree as ET

import requests

from news_terminal.sources import fed_regional as fr
from news_terminal.store import db

VERSION = "fed_regional_v1"

conn = db.connect()

for bank in fr.BANKS:
    try:
        items = fr.LIST_PARSERS[bank](fr.fetch_list(bank))
    except (requests.RequestException, ET.ParseError) as e:
        print("WARNING list failed:", bank, e)
        continue
    seen = db.saved_ids(conn, "fedr_" + bank, VERSION)

    for item in items:
        if item["id"] in seen or item["published_at"] < fr.CUTOFF:
            continue
        try:
            body = fr.parse_page(bank, fr.fetch_page(bank, item))
        except requests.RequestException as e:
            print("WARNING page failed:", item["link"], e)
            continue
        if body == "":
            print("WARNING empty body:", item["link"])
        if db.insert_record(conn, fr.to_record(bank, item, body), VERSION):
            print("saved:", bank, item["title"])
        conn.commit()
        seen.add(item["id"])
        time.sleep(1)

    time.sleep(1)

conn.close()
