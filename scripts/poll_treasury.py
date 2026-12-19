"""One polling pass for Treasury: save new auction results (last 7 days, TreasuryDirect) and new yield-curve numbers (this month, plus last month in the first days of a month).
Input: TreasuryDirect's auctions JSON and home.treasury.gov's yield-curve XML (live); output: new rows in auctions and observations."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
import xml.etree.ElementTree as ET

from news_terminal.sources import treasury
from news_terminal.store import db

VERSION = "treasury_v1"
NY = ZoneInfo("America/New_York")

conn = db.connect()
today = datetime.now(NY).date()

try:
    auctions = treasury.parse_auctions(treasury.fetch(treasury.AUCTIONS_URL, treasury.TREASURY_DIR / "auctions", "json"))   
except (requests.RequestException, ValueError) as e:
    print("WARNING auctions failed:", e)
    auctions = []

for auction in auctions:
    if db.insert_auction(conn, auction, VERSION):
        print("saved auction:", auction["auction_date"], auction["security_term"], "bid-to-cover", auction["bid_to_cover"])
conn.commit()

months = [today]
if today.day <= 3:
    months.insert(0, today.replace(day=1) - timedelta(days=1))

for month in months:
    tag = month.strftime("%Y%m")
    try:
        xml = treasury.fetch(treasury.YIELD_CURVE_URL.format(month=tag), treasury.TREASURY_DIR / "yield_curve" / tag, "xml")
        rows = treasury.parse_yield_curve(xml)
    except (requests.RequestException, ET.ParseError) as e:
        print("WARNING yield curve failed:", tag, e)
        continue
    added = sum(db.insert_observation(conn, "treasury_yc", series, day, value, today, VERSION) for day, series, value in rows)
    if added:
        print("saved yield curve:", tag, added, "numbers")
conn.commit()
conn.close()