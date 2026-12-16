import json
from datetime import datetime, timezone
from pathlib import Path

from news_terminal.sources import fedreg as fr

FIXTURES = Path(__file__).parent / "fixtures"


# the saved public inspection list (94 documents, 2 presidential), parsed
def load_pi():
    return fr.parse_pi(json.loads((FIXTURES / "fedreg_pi_current.json").read_text(encoding="utf-8")))


# the saved published list (newest 20 presidential documents), parsed
def load_docs():
    return fr.parse_docs(json.loads((FIXTURES / "fedreg_documents.json").read_text(encoding="utf-8")))


# public inspection keeps only the 2 presidential documents out of 94
def test_parse_pi_keeps_presidential_only():
    items = load_pi()
    assert [i["document_number"] for i in items] == ["2026-25680", "2026-25681"]


# the EO number comes from "(EO 14443)" in the title; the permit has none
def test_parse_pi_eo_from_title():
    eo, permit = load_pi()
    assert eo["eo"] == "14443"
    assert permit["eo"] is None
    assert eo["subtype"] is None


# titles lose the API's trailing spaces, and filed_at keeps its time
def test_parse_pi_title_and_time():
    eo = load_pi()[0]
    assert eo["title"] == "Violent Crime, National Compact To Defeat; Establishment (EO 14443)"
    assert eo["published_at"] == datetime(2026, 12, 15, 16, 15, tzinfo=timezone.utc)


# the published list gives 20 documents with subtype and EO number from the API
def test_parse_docs():
    items = load_docs()
    assert len(items) == 20
    first = items[0]
    assert first["document_number"] == "2026-25588"
    assert first["title"] == "Protecting Americans From Foreign Extremism"
    assert first["subtype"] == "Executive Order"
    assert first["eo"] == "14442"
    assert first["raw_text_url"].endswith("2026-25588.txt")


# publication_date (no time) becomes midnight New York time, stored in UTC
def test_parse_docs_date_is_ny_midnight_in_utc():
    first = load_docs()[0]
    assert first["published_at"] == datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)
    assert first["published_at"].tzinfo == timezone.utc


# published text: only the <pre> part is kept, with no tags and no null characters
def test_text_to_body_published():
    raw = (FIXTURES / "fedreg_2026-25588.txt").read_text(encoding="utf-8")
    assert "\x00" in raw
    body = fr.text_to_body(raw)
    assert body.startswith("[Federal Register Volume 91, Number 239")
    assert body.endswith("Billing code 4710-05-P")
    assert "\x00" not in body
    assert "<a" not in body and "<pre>" not in body
    assert "By the authority vested in me" in body


# public inspection text is plain already and only gets trimmed
def test_text_to_body_public_inspection():
    raw = (FIXTURES / "fedreg_pi_2026-25680.txt").read_text(encoding="utf-8")
    body = fr.text_to_body(raw)
    assert body.startswith("EXECUTIVE ORDER\n14443")
    assert body.endswith("Publication Date: 12/16/2026]")


# an executive order gets the fedreg, fr:<subtype> and eo:<n> tags
def test_to_record_executive_order():
    item = load_docs()[0]
    record = fr.to_record(item, "fedreg", "body text")
    assert record.source == "fedreg"
    assert record.source_id == "2026-25588"
    assert record.url == item["url"]
    assert record.headline == item["title"]
    assert record.body == "body text"
    assert record.tags == ["fedreg", "fr:executive_order", "eo:14442"]
    assert record.collected_at.tzinfo == timezone.utc


# a proclamation has a subtype but no EO number
def test_to_record_proclamation():
    item = next(i for i in load_docs() if i["subtype"] == "Proclamation")
    assert fr.to_record(item, "fedreg", "").tags == ["fedreg", "fr:proclamation"]


# a public inspection EO has an EO tag but no subtype; the permit has only "fedreg"
def test_to_record_public_inspection():
    eo, permit = load_pi()
    assert fr.to_record(eo, "fedreg_pi", "").tags == ["fedreg", "eo:14443"]
    assert fr.to_record(permit, "fedreg_pi", "").tags == ["fedreg"]


# fetch_text reads an already saved file and never goes to the network
def test_fetch_text_uses_saved_file(tmp_path, monkeypatch):
    path = tmp_path / "2026-25588.txt"
    path.write_bytes(b"saved text")

    def no_network(*args, **kwargs):
        raise AssertionError("fetch_text went to the network")

    monkeypatch.setattr(fr.requests, "get", no_network)
    assert fr.fetch_text("https://example.invalid/x.txt", path) == "saved text"


# a fake response, so fetch_json can be tested without the network
class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass

    def json(self):
        return json.loads(self.content)


# fetch_json saves a raw copy the first time and when the list changes, not when it is the same
def test_fetch_json_saves_only_changes(tmp_path, monkeypatch):
    responses = [b'{"results": [1]}', b'{"results": [1]}', b'{"results": [2]}']
    # a stamp is only used when a file is saved
    stamps = iter(["20261215T120000Z", "20261215T121000Z"])

    monkeypatch.setattr(fr.requests, "get", lambda *a, **k: FakeResponse(responses.pop(0)))

    class FakeDatetime:
        @staticmethod
        def now(tz):
            class Stamp:
                def strftime(self, fmt):
                    return next(stamps)
            return Stamp()

    monkeypatch.setattr(fr, "datetime", FakeDatetime)

    assert fr.fetch_json("u", {}, tmp_path) == {"results": [1]}
    fr.fetch_json("u", {}, tmp_path)
    assert fr.fetch_json("u", {}, tmp_path) == {"results": [2]}

    saved = sorted(p.name for p in tmp_path.glob("*.json"))
    assert saved == ["20261215T120000Z.json", "20261215T121000Z.json"]
