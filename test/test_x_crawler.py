"""Tests for the X link crawler on small made-up timeline pages; no browser or network needed."""
from news_terminal.sources import x_crawler


# v1: X's old layout
# def post(id, handle="me", context=""):
#     social = f'<div data-testid="socialContext">{context}</div>' if context else ""
#     return f'<article data-testid="tweet">{social}<a href="/{handle}/status/{id}"><time datetime="2026-12-21T00:00:00.000Z"></time></a></article>'
# v2: X's new layout (2026-12-31)
def post(id, handle="me", context=""):
    social = f'<div id="_R_{id}_-social">{context}</div>' if context else ""
    return f'<div role="article" data-href="/{handle}/status/{id}"><article role="none">{social}</article></div>'


class FakePage:
    """Shows the next page after each scroll, like a timeline that loads more posts."""

    def __init__(self, *pages):
        self.pages, self.shown = pages, 0
        self.mouse = self

    def content(self):
        return self.pages[min(self.shown, len(self.pages) - 1)]

    def wheel(self, x, y):
        self.shown += 1

    def goto(self, *args, **kwargs): pass
    def wait_for_selector(self, *args, **kwargs): pass
    def wait_for_timeout(self, ms): pass


def fetch(tmp_path, monkeypatch, newest_id, *pages):
    monkeypatch.setattr(x_crawler, "TIMELINE_DIR", tmp_path)
    page = FakePage(*pages)
    new, reached = x_crawler.fetch_links(page, "me", newest_id)
    return sorted(int(link.split("/")[-1]) for link, posted in new), reached, page.shown


# ads by others, the pinned post and reposts (also of the account's own old posts) are left out
def test_parse_links_skips():
    html = post(1, context="Pinned") + post(2, context="me reposted") + post(3, handle="other") + post(9)
    assert [link for link, posted in x_crawler.parse_links(html, "me")] == ["https://x.com/me/status/9"]


# an old post inside a thread or an own repost near the top doesn't stop the scroll early
def test_old_post_near_top_does_not_stop(tmp_path, monkeypatch):
    first = post(2, context="me reposted") + post(20) + post(3) + post(19)
    second = first + post(18) + post(10) + post(9) + post(8)
    assert fetch(tmp_path, monkeypatch, 10, first, second) == ([18, 19, 20], True, 1)


# nothing new: stops on the first page
def test_nothing_new(tmp_path, monkeypatch):
    assert fetch(tmp_path, monkeypatch, 10, post(10) + post(9) + post(8)) == ([], True, 0)


# saved posts never reached: every new post is kept and the possible gap is reported
def test_gap(tmp_path, monkeypatch):
    new, reached, shown = fetch(tmp_path, monkeypatch, 10, post(30) + post(29) + post(28))
    assert (new, reached) == ([28, 29, 30], False)
