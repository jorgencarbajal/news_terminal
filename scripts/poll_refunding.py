"""One polling pass for Treasury's quarterly refunding: read the "most recent documents" page, save each press release not saved yet as an article and each file (PDF/XML/XLS) as a raw copy.
Input: the list page on home.treasury.gov (live) and the articles table; output: new rows in articles (source treasury_qr) and raw files under data/raw/treasury/refunding/."""
import time

import requests

from news_terminal.sources import refunding, treasury
from news_terminal.store import db

VERSION = "refunding_v1"

conn = db.connect()
links = refunding.parse_list(treasury.fetch(refunding.LIST_URL, refunding.QR_DIR / "list", "html"))
seen = db.saved_ids(conn, "treasury_qr", VERSION)

for link in links:
    name = link["url"].rsplit("/", 1)[1]
    is_release = "/news/press-releases/" in link["url"]
    if is_release and name in seen:
        continue
    try:
        data = refunding.fetch_doc(link)
    except requests.RequestException as e:
        print("WARNING", name, "failed:", e)
        continue
    if is_release:
        body = refunding.parse_page(data)
        if body == "":
            print("WARNING empty body:", link["url"])
        if db.insert_record(conn, refunding.to_record(link, body), VERSION):
            print("saved:", link["title"])
        conn.commit()
    time.sleep(1)

conn.close()
