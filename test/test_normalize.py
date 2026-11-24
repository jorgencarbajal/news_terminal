from news_terminal.normalize import normalize_text


def test_html_entities():
    """
    - &amp; and &#39; become & and '
    """
    assert normalize_text("AT&amp;T&#39;s Outlook") == "at&t's outlook"


def test_unicode_lookalikes():
    """
    - non-breaking space becomes a normal space, … becomes ...
    """
    assert normalize_text("Fed\xa0Cuts Rates…") == "fed cuts rates..."


def test_whitespace():
    """
    - runs of spaces, tabs and newlines collapse to one space, ends are trimmed
    """
    assert normalize_text("  Stocks   Fall\t\nSharply ") == "stocks fall sharply"


def test_lowercase():
    """
    - FED, Fed and fed all match the same rule
    """
    assert normalize_text("FED") == normalize_text("Fed") == "fed"
