import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import report

NOW = datetime(2026, 12, 15, 19, 0, tzinfo=timezone.utc)


# normal hour: quiet priority, clock + total in the title, cnbc's empty bodies ignored (feed-only)
def test_normal():
    stats = [("cnbc", 100, 5, NOW - timedelta(hours=1), 5), ("fedreg", 24, 2, NOW - timedelta(hours=2), 0)]
    title, body, priority = report.build_message(stats, [], NOW)
    assert title == "14:00 +7"
    assert priority == 2
    assert body == "cnbc  +5  (total 100)\nfedreg  +2  (total 24)"


# a source past its quiet limit becomes the title and buzzes
def test_quiet():
    stats = [("cnbc", 100, 0, NOW - timedelta(hours=7), 0)]
    title, body, priority = report.build_message(stats, [], NOW)
    assert title == "PROBLEM: QUIET cnbc: nothing new for 7h"
    assert priority == 4
    assert body.splitlines()[0] == "QUIET cnbc: nothing new for 7h"


# failed poller and empty bodies both listed first, failed poller first of all
def test_failed_and_empty():
    stats = [("whitehouse", 50, 2, NOW, 1)]
    title, body, priority = report.build_message(stats, ["poll-fed"], NOW)
    assert title == "PROBLEM: FAILED poll-fed"
    assert body.splitlines()[:2] == ["FAILED poll-fed", "EMPTY whitehouse: 1 new rows with no body"]


# nightly text is added after a blank line
def test_nightly():
    nightly = report.nightly_text([("fedreg", 24, 3, NOW, 0)], 12.5, {"fedreg": 1.2})
    title, body, priority = report.build_message([("fedreg", 24, 0, NOW, 0)], [], NOW, nightly)
    assert body == "fedreg  +0  (total 24)\n\nDay:\nfedreg  +3\nDatabase: 12.5 MB\nRaw files:\nfedreg  1.2 MB"