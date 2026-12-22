"""Tests for turning Bright Data posts into Records; no network needed."""
from news_terminal.sources.x_brightdata import to_record

POST = {"id": "2", "url": "https://x.com/me/status/2", "user_posted": "me", "date_posted": "2026-12-21T15:00:00.000Z",
        "timestamp": "2026-12-21T15:05:00.000Z", "description": "Rates are up &amp; rising\nMore below", "quoted_post": None}
QUOTED = {"post_id": "1", "profile_id": "other", "description": "$NVDA falls 3%"}


# no quoted post: the body is just the post's own text
def test_plain_post():
    record = to_record(POST)
    assert (record.headline, record.body, record.tickers) == ("Rates are up & rising", "Rates are up & rising\nMore below", [])


# the quoted post goes at the end of the body, and its cashtags count too
def test_quoted_post():
    record = to_record(POST | {"quoted_post": QUOTED})
    assert record.headline == "Rates are up & rising"
    assert record.body == "Rates are up & rising\nMore below\n\nQuoting @other: $NVDA falls 3%"
    assert record.tickers == ["NVDA"]


# a quote with no text of its own uses the quoted post as headline
def test_quote_without_own_text():
    assert to_record(POST | {"description": None, "quoted_post": QUOTED}).headline == "Quoting @other: $NVDA falls 3%"


# Bright Data can send a quoted post with empty fields
def test_empty_quoted_post():
    assert to_record(POST | {"quoted_post": {"post_id": None, "profile_id": None, "description": None}}).body == "Rates are up & rising\nMore below"
