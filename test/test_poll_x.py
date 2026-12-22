"""Tests for the X poller's unfinished jobs and failed links; the crawl, Bright Data and the database are faked."""
import sys

from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import poll_x as px

A, B = "https://x.com/me/status/1", "https://x.com/me/status/2"


class FakeConn:
    def __enter__(self): return self
    def __exit__(self, *args): pass


@pytest.fixture
def world(tmp_path, monkeypatch):
    """w.links = what the crawl finds, w.problem = what download raises, w.bad = post IDs Bright Data can't get; w.sent and w.rows are the results."""
    w = SimpleNamespace(links=[A], problem=None, bad=set(), sent=[], rows=set())
    monkeypatch.setattr(px, "STATE_FILE", tmp_path / "x_jobs.json")
    monkeypatch.setattr(px, "crawl", lambda newest: (w.links, []))

    def trigger(links):
        w.sent.append(links)
        return f"s{len(w.sent)}"

    def download(snapshot):
        if w.problem:
            raise w.problem
        ids = [link.split("/")[-1] for link in w.sent[int(snapshot[1:]) - 1]]
        return [{"error": "dead_page"} if i in w.bad else {"id": i} for i in ids]

    def insert(conn, record, version):
        w.rows.add(record.source_id)
        return True

    monkeypatch.setattr(px.x_brightdata, "trigger", trigger)
    monkeypatch.setattr(px.x_brightdata, "download", download)
    monkeypatch.setattr(px.x_brightdata, "to_record", lambda post: SimpleNamespace(source_id=post["id"], headline="h"))
    monkeypatch.setattr(px.db, "connect", FakeConn)
    monkeypatch.setattr(px.db, "newest_x_id", lambda conn, handle: None)
    monkeypatch.setattr(px.db, "insert_record", insert)
    return w


# nothing left over after a normal run
def test_normal(world):
    px.main()
    assert (world.sent, world.rows, px.load_state()) == ([[A]], {"1"}, {"jobs": [], "failed": {}})


# a slow job is collected by the next run; its links aren't paid for twice
def test_slow_job(world):
    world.problem = TimeoutError("slow")
    px.main()
    world.problem, world.links = None, [A, B]
    px.main()
    assert (world.sent, world.rows, px.load_state()["jobs"]) == ([[A], [B]], {"1", "2"}, [])


# slow twice in a row counts as a failed run (so the phone report shows it), and after 4 runs the links are sent again
def test_stuck_job(world):
    world.problem = TimeoutError("slow")
    px.main()
    for _ in range(3):
        with pytest.raises(SystemExit):
            px.main()
    world.problem, world.links = None, []
    px.main()
    assert (world.sent, world.rows) == ([[A], [A]], {"1"})


# a job Bright Data gave up on is sent again on the next run
def test_failed_job(world):
    world.problem = RuntimeError("failed")
    with pytest.raises(SystemExit):
        px.main()
    world.problem, world.links = None, []
    px.main()
    assert (world.sent, world.rows, px.load_state()) == ([[A], [A]], {"1"}, {"jobs": [], "failed": {}})


# one missing post is retried even though newer posts were saved
def test_missing_post_retried(world):
    world.links, world.bad = [A, B], {"1"}
    px.main()
    world.links, world.bad = [], set()
    px.main()
    assert (world.sent, world.rows) == ([[A, B], [A]], {"1", "2"})


# a post that never works is sent 3 times, then left alone, even if the crawl keeps finding it
def test_give_up(world):
    world.bad = {"1"}
    for _ in range(5):
        px.main()
    assert (world.sent, px.load_state()["failed"]) == ([[A]] * 3, {A: 3})
