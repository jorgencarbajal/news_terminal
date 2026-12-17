"""One polling pass for the Fed Board: fetch the feeds, then fetch, parse and save every new item.
Input: the Fed feeds (live) and the articles table (items already saved); output: new rows in articles."""

# import json
import time
# from dataclasses import asdict
# from pathlib import Path

import requests

from news_terminal.record import Record
from news_terminal.store import db
from news_terminal.sources import fed

# v1: first parser (body div only; no minutes or implementation notes)
# OUT = Path("data/derived/fed_v1.jsonl")
# v2: parse_page handles 3 layouts; follows links to minutes and implementation notes
# OUT = Path("data/derived/fed_v2.jsonl")
VERSION = "fed_v2"
conn = db.connect()
seen = db.saved_ids(conn, "fed_board", VERSION)

# seen = set()

def save(record: Record) -> None:
    # OUT.parent.mkdir(parents=True, exist_ok=True)
    # with OUT.open("a", encoding="utf-8") as f:
    #     f.write(json.dumps(asdict(record), default=str) + "\n")
    # seen.add(record.source_id)
    # print("saved:", record.headline)
    if db.insert_record(conn, record, VERSION):
        print("saved:", record.headline)
    conn.commit()
    seen.add(record.source_id)

# if OUT.exists():
#     for line in OUT.read_text(encoding="utf-8").splitlines():
#         seen.add(json.loads(line)["source_id"])

for name, url in fed.FEEDS.items():
    try:
        items = fed.parse_feed(fed.fetch_feed(name, url))
    except requests.RequestException as e:
        print("WARNING feed failed:", name, e)
        continue

    for item in items:
        if item["guid"] in seen:
            continue

        # Linked pages are saved before the press release itself, so if one fails,
        # the press release isn't marked as seen and the whole item is retried next run.
        try:
            html = fed.fetch_page(item["link"])
            body = fed.parse_page(html)

            if not body:
                print("WARNING empty body:", item["link"])

            for link in fed.linked_pages(html):
                if link in seen:
                    continue
                subtype = "minutes" if "fomcminutes" in link else "implementation_note"
                linked = dict(item, guid=link, link=link)
                linked_body = fed.parse_page(fed.fetch_page(link))
                save(fed.to_record(linked, linked_body, subtype))
                time.sleep(1)

            save(fed.to_record(item, body))
        except requests.RequestException as e:
            print("WARNING page failed:", item["link"], e)

        time.sleep(1)

conn.close()