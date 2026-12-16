from datetime import timezone
from pathlib import Path

from news_terminal.sources import truthsocial as ts

FIXTURES = Path(__file__).parent / "fixtures"


# the saved Truth Social feed, parsed
def load_items():
    return ts.parse_feed((FIXTURES / "truthsocial_feed.xml").read_bytes())


# first post in the feed with the given post type
def first_of(post_type):
    return next(i for i in load_items() if i["post_type"] == post_type)


# the feed parses into 100 posts with every field filled and UTC dates
def test_parse_feed():
    items = load_items()
    assert len(items) == 100
    first = items[0]
    assert first["original_id"] == "117797460129314772"
    assert first["original_url"] == "https://truthsocial.com/@realDonaldTrump/117797460129314772"
    assert first["link"] == "https://www.trumpstruth.org/statuses/43958"
    assert first["post_type"] == "quote"
    assert first["description"] != ""
    assert first["published_at"].tzinfo == timezone.utc


# every post has one of the three known types and a unique Truth Social id
def test_post_types_and_ids():
    items = load_items()
    assert {i["post_type"] for i in items} == {"original", "quote", "repost"}
    ids = [i["original_id"] for i in items]
    assert all(ids)
    assert len(set(ids)) == len(ids)


# a video-only post's body is just the link label, so it isn't empty
def test_media_only_body():
    item = load_items()[1]
    assert item["title"].startswith("Video post from")
    assert ts.html_to_text(item["description"]) == "View video"


# HTML becomes plain paragraphs: tags gone, empty <p> dropped
def test_html_to_text():
    html = '<p></p><p>Hello <a href="https://x.com">world</a></p><blockquote><p>Quoted.</p></blockquote>'
    assert ts.html_to_text(html) == "Hello world\n\nQuoted."


# a repost's record has its source, id, url, tags and a body with the reposted text
def test_to_record_repost():
    record = ts.to_record(first_of("repost"))
    assert record.source == "truthsocial"
    assert record.source_id.isdigit()
    assert record.url.startswith("https://truthsocial.com/@realDonaldTrump/")
    assert record.tags == ["truthsocial", "ts:repost"]
    assert "Reposted" in record.body
    assert record.author == "Donald J. Trump"


# no post in the saved feed ends up with an empty body or leftover HTML tags
def test_all_bodies_clean():
    for item in load_items():
        body = ts.to_record(item).body
        assert body != ""
        assert "<" not in body
