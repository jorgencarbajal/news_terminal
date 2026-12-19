import json
from datetime import date
from pathlib import Path

from news_terminal.sources import treasury

FIXTURES = Path(__file__).parent / "fixtures"


# the saved TreasuryDirect reply (last 30 days of auctions, Dec 18), parsed
def load_auctions():
    return treasury.parse_auctions((FIXTURES / "treasury_auctions.json").read_bytes())


# the saved December 2026 yield curve (Dec 1-18), parsed
def load_curve():
    return treasury.parse_yield_curve((FIXTURES / "treasury_yield_curve.xml").read_bytes())


# find one parsed auction by its CUSIP and date
def auction(cusip, day):
    return next(a for a in load_auctions() if a["cusip"] == cusip and a["auction_date"] == day)


# text numbers become floats; empty text becomes None
def test_number():
    assert treasury.number("2.72") == 2.72
    assert treasury.number("95000000000") == 95000000000.0
    assert treasury.number("") is None
    assert treasury.number(None) is None


# all 37 auctions in the reply have results; the full record is kept as raw
def test_parse_auctions():
    auctions = load_auctions()
    assert len(auctions) == 37
    assert all(a["bid_to_cover"] for a in auctions)
    assert all(a["raw"]["cusip"] == a["cusip"] for a in auctions)


# the Dec 14 13-week bill: a discount rate and an investment rate, no high yield; who bought it
def test_parse_auctions_bill():
    bill = auction("912797UD7", date(2026, 12, 14))
    assert bill["issue_date"] == date(2026, 12, 17)
    assert (bill["security_type"], bill["security_term"]) == ("Bill", "13-Week")
    assert bill["offering_amount"] == 95_000_000_000
    assert (bill["high_yield"], bill["high_rate"], bill["investment_rate"]) == (None, 4.28, 4.387)
    assert bill["bid_to_cover"] == 2.72
    assert bill["dealers_awarded"] == 34_919_292_500
    assert bill["indirect_awarded"] == 47_630_974_600
    assert bill["direct_awarded"] == 8_468_070_000
    assert bill["soma_awarded"] == 7_433_862_400


# the Dec 8 10-year reopening (term "9-Year 11-Month"): a high yield, no bill rates
def test_parse_auctions_note():
    note = auction("91282CRX1", date(2026, 12, 8))
    assert note["security_type"] == "Note"
    assert note["security_term"] == "9-Year 11-Month"
    assert (note["high_yield"], note["high_rate"], note["investment_rate"]) == (4.977, None, None)
    assert note["bid_to_cover"] == 2.64


# a floating-rate note has no yield or rate (its discount margin stays in raw)
def test_parse_auctions_frn():
    frn = auction("91282CRS2", date(2026, 11, 24))
    assert (frn["high_yield"], frn["high_rate"], frn["investment_rate"]) == (None, None, None)
    assert frn["raw"]["highDiscountMargin"] == "0.050"


# an auction whose results aren't in yet (empty bid-to-cover) is skipped
def test_parse_auctions_skips_without_results():
    record = json.loads((FIXTURES / "treasury_auctions.json").read_bytes())[0]
    pending = dict(record, bidToCoverRatio="")
    assert treasury.parse_auctions(json.dumps([pending]).encode()) == []


# 14 days x 14 maturities; BC_30YEARDISPLAY and Id are skipped
def test_parse_yield_curve():
    rows = load_curve()
    assert len(rows) == 196
    assert rows[0] == (date(2026, 12, 1), "BC_1MONTH", 4.30)
    assert rows[-1] == (date(2026, 12, 18), "BC_30YEAR", 5.37)
    names = {name for _, name, _ in rows}
    assert len(names) == 14
    assert "BC_30YEARDISPLAY" not in names
    assert (date(2026, 12, 18), "BC_10YEAR", 4.98) in rows


# an empty maturity field gives None
def test_parse_yield_curve_empty_field():
    xml = f"""<feed xmlns:d="{treasury.D[1:-1]}" xmlns:m="{treasury.M[1:-1]}"><entry><content><m:properties>
    <d:NEW_DATE>2024-01-02T00:00:00</d:NEW_DATE><d:BC_1_5MONTH m:null="true" /><d:BC_10YEAR>3.95</d:BC_10YEAR>
    </m:properties></content></entry></feed>""".encode()
    assert treasury.parse_yield_curve(xml) == [(date(2024, 1, 2), "BC_1_5MONTH", None), (date(2024, 1, 2), "BC_10YEAR", 3.95)]


# fetch saves a raw copy only when the reply changed since the last saved copy
def test_fetch_saves_only_changes(tmp_path, monkeypatch):
    class Reply:
        def __init__(self, content):
            self.content = content
        def raise_for_status(self):
            pass

    folder = tmp_path / "auctions"
    folder.mkdir()
    (folder / "20260101T000000Z.json").write_bytes(b"old")

    monkeypatch.setattr(treasury.requests, "get", lambda *args, **kwargs: Reply(b"old"))
    assert treasury.fetch("url", folder, "json") == b"old"
    assert len(list(folder.glob("*.json"))) == 1

    monkeypatch.setattr(treasury.requests, "get", lambda *args, **kwargs: Reply(b"new"))
    assert treasury.fetch("url", folder, "json") == b"new"
    assert len(list(folder.glob("*.json"))) == 2
