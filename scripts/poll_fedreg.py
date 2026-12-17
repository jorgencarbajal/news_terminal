"""One polling pass for the Federal Register: fetch both lists, then fetch the text of every new presidential document and save it.
Input: the Federal Register API (live) and the articles table (documents already saved); output: new rows in articles."""
import time
from collections.abc import Callable
import requests

from news_terminal.store import db
from news_terminal.sources import fedreg as fr

VERSION = "fedreg_v1"
conn = db.connect()

def poll(source: str, url: str, params: dict, parse: Callable[[dict], list[dict]]) -> None:
    """
    fetch one list, then fetch, parse and save every document not saved yet
    """
    try:
        items = parse(fr.fetch_json(url, params, fr.FR_DIR / source / "lists"))
    except requests.RequestException as e:
        print("WARNING list failed:", source, e)
        return

    seen = db.saved_ids(conn, source, VERSION)

    for item in items:
        if item["document_number"] in seen:
            continue

        path = fr.FR_DIR / source / "text" / f"{item['document_number']}.txt"

        try:
            body = fr.text_to_body(fr.fetch_text(item["raw_text_url"], path))
        except requests.RequestException as e:
            print("WARNING text failed:", item["url"], e)
            continue

        if body == "":
            print("WARNING empty body:", item["url"])
        if db.insert_record(conn, fr.to_record(item, source, body), VERSION):
            print("saved:", item["title"])
        conn.commit()
        time.sleep(1)

poll("fedreg_pi", fr.PI_URL, fr.PI_PARAMS, fr.parse_pi)
poll("fedreg", fr.DOCS_URL, fr.DOCS_PARAMS, fr.parse_docs)

conn.close()