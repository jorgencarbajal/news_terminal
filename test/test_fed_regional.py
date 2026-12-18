from datetime import datetime, timezone
from pathlib import Path

from news_terminal.sources import fed_regional as fr

FIXTURES = Path(__file__).parent / "fixtures"

# a tiny San Francisco feed: one Daly speech and one link to another Fed official's speech (dropped)
SF_FEED = b"""<rss><channel>
<item><title>Many Voices, One Purpose</title>
<link>https://www.frbsf.org/news-and-media/speeches/mary-c-daly/2026/04/many-voices-one-purpose/</link>
<description>Remarks at the Commonwealth Club.</description>
<pubDate>Wed, 08 Apr 2026 17:05:00 +0000</pubDate></item>
<item><title>Payments in the Age of AI Agents</title>
<link>https://www.frbsf.org/news-and-media/speeches/system-speeches/2026/09/payments-in-the-age-of-ai-agents/</link>
<pubDate>Tue, 29 Sep 2026 23:00:00 +0000</pubDate></item>
</channel></rss>"""


# one bank's saved list page or feed (Dec 18), parsed
def load_list(bank, name):
    return fr.LIST_PARSERS[bank]((FIXTURES / name).read_bytes())


# one bank's saved speech page, parsed into a body
def load_body(bank):
    return fr.parse_page(bank, (FIXTURES / f"fedr_{bank}_speech.html").read_bytes())


# New York's page lists every speech back to 1996; the speaker is the name before the colon, dated midnight New York time
def test_parse_ny():
    items = load_list("ny", "fedr_ny_list.html")
    assert len(items) == 716
    first = items[0]
    assert first["id"] == "wil261215"
    assert first["link"] == "https://www.newyorkfed.org/newsevents/speeches/2026/wil261215"
    assert first["title"] == "Williams: Undiscovered Country"
    assert first["author"] == "Williams"
    assert first["published_at"] == datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)
    assert sum(i["published_at"] >= fr.CUTOFF for i in items) == 36


# rows that wrap the real link inside an outer link to "#" use the inner link (here Williams' Jun 25 remarks on the Teller Window site)
def test_parse_ny_wrapped_link():
    items = load_list("ny", "fedr_ny_list.html")
    assert not any(i["link"].endswith("#") for i in items)
    item = next(i for i in items if i["title"] == "Williams: The Strategy and the Goals")
    assert item["id"] == "the-strategy-and-the-goals"
    assert item["link"] == "https://tellerwindow.newyorkfed.org/2026/06/25/the-strategy-and-the-goals/"


# Dallas's feed: Logan's speeches get her name, other leaders' don't; the CST time is read correctly
def test_parse_dallas():
    items = load_list("dallas", "fedr_dallas_feed.xml")
    assert len(items) == 100
    logan, other = items[0], items[1]
    assert logan["id"] == "lkl261113"
    assert logan["author"] == "Lorie K. Logan"
    assert logan["published_at"] == datetime(2026, 11, 13, 14, 40, tzinfo=timezone.utc)
    assert other["id"] == "261113eg"
    assert other["author"] == ""


# San Francisco: the saved feed (Dec 18) has no Daly speeches, so nothing is kept; in the tiny feed only Daly's is kept
def test_parse_sf():
    assert load_list("sf", "fedr_sf_feed.xml") == []
    items = fr.parse_sf(SF_FEED)
    assert [i["id"] for i in items] == ["many-voices-one-purpose"]
    assert items[0]["author"] == "Mary C. Daly"
    assert items[0]["summary"] == "Remarks at the Commonwealth Club."


# Richmond's list: 10 speeches (the row without a link is skipped), with time, speaker and summary from the row
def test_parse_richmond():
    items = load_list("richmond", "fedr_richmond_list.html")
    assert len(items) == 10
    first = items[0]
    assert first["id"] == "barkin_speech_20261109"
    assert first["link"] == "https://www.richmondfed.org/press_room/speeches/thomas_i_barkin/2026/barkin_speech_20261109"
    assert first["title"] == "The Rooms Driving the Economy"
    assert first["author"] == "Tom Barkin"
    assert first["summary"].startswith("President Tom Barkin explores")
    assert first["published_at"] == datetime(2026, 11, 9, 17, 15, tzinfo=timezone.utc)


# a list is saved again only when its speech IDs change, not when only the page's tokens change
def test_fetch_list_saves_only_new_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(fr, "FEDR_DIR", tmp_path)
    page = (FIXTURES / "fedr_richmond_list.html").read_bytes()
    folder = tmp_path / "richmond" / "lists"
    folder.mkdir(parents=True)
    (folder / "20260101T000000Z.html").write_bytes(page)

    class Reply:
        def __init__(self, content):
            self.content = content
        def raise_for_status(self):
            pass

    # same speeches, different token: no new copy
    new_token = page.replace(b"__RequestVerificationToken", b"__RequestVerificationTokenX")
    monkeypatch.setattr(fr.requests, "get", lambda *args, **kwargs: Reply(new_token))
    fr.fetch_list("richmond")
    assert len(list(folder.glob("*.html"))) == 1

    # a new speech ID: a new copy
    new_speech = page.replace(b"barkin_speech_20261109", b"barkin_speech_20261201")
    monkeypatch.setattr(fr.requests, "get", lambda *args, **kwargs: Reply(new_speech))
    fr.fetch_list("richmond")
    assert len(list(folder.glob("*.html"))) == 2


# a page already saved is read from disk, never downloaded again
def test_fetch_page_reads_saved_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(fr, "FEDR_DIR", tmp_path)
    saved = tmp_path / "ny" / "pages" / "wil261215.html"
    saved.parent.mkdir(parents=True)
    saved.write_bytes(b"saved copy")
    item = load_list("ny", "fedr_ny_list.html")[0]
    assert fr.fetch_page("ny", item) == b"saved copy"


# each bank's body block gives the full speech
def test_parse_page_each_bank():
    ny = load_body("ny")
    assert ny.startswith("Introduction")
    assert "undiscovered country" in ny
    dallas = load_body("dallas")
    assert dallas.startswith("November 13, 2026")
    assert "Lorie Logan is president and CEO of the Federal Reserve Bank of Dallas." in dallas
    assert "Mary C. Daly" in load_body("sf")
    richmond = load_body("richmond")
    assert richmond.startswith("Thanks for the kind introduction")
    assert "\n\n\n" not in richmond


# a page without the bank's body block gives an empty body
def test_parse_page_missing_block():
    assert fr.parse_page("ny", b"<html><body><p>no article</p></body></html>") == ""


# the record: source fedr_<bank>, tags fed_regional and fedr:<bank>, speaker and summary from the list
def test_to_record():
    item = load_list("richmond", "fedr_richmond_list.html")[0]
    record = fr.to_record("richmond", item, "text")
    assert record.source == "fedr_richmond"
    assert record.source_id == "barkin_speech_20261109"
    assert record.tags == ["fed_regional", "fedr:richmond"]
    assert record.author == "Tom Barkin"
    assert record.summary.startswith("President Tom Barkin")
    assert record.body == "text"
