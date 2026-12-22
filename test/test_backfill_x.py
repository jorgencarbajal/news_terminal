"""Tests for the X backfill; Bright Data and the database are faked."""
import gzip
import json
import sys

from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import backfill_x as bf

LINKS = [f"https://x.com/me/status/{i}" for i in range(1, 6)]


class FakeConn:
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def commit(self): pass


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Two links per job, rows kept in a set; returns (links sent, rows saved, a switch that makes downloads fail)."""
    sent, rows, broken = [], set(), []
    monkeypatch.setattr(bf, "LINKS_FILE", tmp_path / "links.txt")
    monkeypatch.setattr(bf, "JOBS_FILE", tmp_path / "jobs.jsonl")
    monkeypatch.setattr(bf, "BATCH", 2)
    monkeypatch.setattr(bf.x_brightdata, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["backfill_x.py"])
    monkeypatch.setattr("builtins.input", lambda text: "yes")
    bf.LINKS_FILE.write_text("\n".join(LINKS))

    def trigger(links):
        sent.append(links)
        return f"s{len(sent)}"

    def download(snapshot):
        if broken:
            raise TimeoutError(snapshot)
        posts = [{"id": link.split("/")[-1]} for link in sent[int(snapshot[1:]) - 1]]
        (tmp_path / f"t_{snapshot}.json.gz").write_bytes(gzip.compress(json.dumps(posts).encode()))
        return posts

    def insert(conn, record, version):
        new = record not in rows
        rows.add(record)
        return new

    monkeypatch.setattr(bf.x_brightdata, "trigger", trigger)
    monkeypatch.setattr(bf.x_brightdata, "download", download)
    monkeypatch.setattr(bf.x_brightdata, "to_record", lambda post: post["id"])
    monkeypatch.setattr(bf.db, "connect", FakeConn)
    monkeypatch.setattr(bf.db, "insert_record", insert)
    monkeypatch.setattr(bf.db, "saved_ids", lambda conn, source, version: set(rows))
    return sent, rows, broken


# a small test run, then the rest: every link is sent exactly once
def test_limit_then_rest(world, monkeypatch):
    sent, rows, broken = world
    monkeypatch.setattr(sys, "argv", ["backfill_x.py", "1"])
    bf.main()
    assert sent == [LINKS[:1]]
    monkeypatch.setattr(sys, "argv", ["backfill_x.py"])
    bf.main()
    assert [link for batch in sent for link in batch] == LINKS
    assert rows == {"1", "2", "3", "4", "5"}


# a job that times out is already paid for: the rerun downloads it instead of sending its links again
def test_resume_after_timeout(world):
    sent, rows, broken = world
    broken.append(True)
    with pytest.raises(TimeoutError):
        bf.main()
    broken.clear()
    bf.main()
    assert [link for batch in sent for link in batch] == LINKS
    assert rows == {"1", "2", "3", "4", "5"}


# a slow job is waited for, not given up on after the first 5 minutes
def test_slow_job(world, monkeypatch):
    sent, rows, broken = world
    broken.append(True)
    download, calls = bf.x_brightdata.download, []

    def slow(snapshot):
        calls.append(snapshot)
        if len(calls) == 3:
            broken.clear()
        return download(snapshot)

    monkeypatch.setattr(bf.x_brightdata, "download", slow)
    bf.main()
    assert calls[:3] == ["s1", "s1", "s1"]
    assert rows == {"1", "2", "3", "4", "5"}


# nothing is sent without a typed yes
def test_no_means_no(world, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda text: "no")
    bf.main()
    assert world[0] == []
