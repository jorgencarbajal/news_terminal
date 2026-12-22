"""One-off backfill for X: collects the full records of the post links the trial crawl already found (Dec 8-21, 2026) through Bright Data.
Input: data/state/x_backfill_links.txt, one link per line, oldest first; output: new rows in articles, raw answers under data/raw/x/records/ and data/state/x_backfill_jobs.jsonl.

uv run python scripts/backfill_x.py 20   # only the first 20 links, as a test
uv run python scripts/backfill_x.py      # everything that's left
Stop it any time: a rerun picks up the jobs already paid for and never sends a link twice."""
import gzip
import json
import sys

from pathlib import Path

from news_terminal.sources import x_brightdata
from news_terminal.store import db

VERSION = "x_v1"
LINKS_FILE = Path("data/state/x_backfill_links.txt")
JOBS_FILE = Path("data/state/x_backfill_jobs.jsonl")
BATCH = 200
WAITS = 12        # x_brightdata.download waits 5 minutes each time, so an hour per job
PRICE = 0.0015   # USD per post once the 5,000 free ones a month are used


def load_jobs() -> list[dict]:
    """Returns the jobs already sent to Bright Data, each with its snapshot ID and links."""
    return [json.loads(line) for line in JOBS_FILE.read_text().splitlines()] if JOBS_FILE.exists() else []


def get_posts(snapshot_id: str) -> list[dict]:
    """Returns a job's posts from the saved raw file if there is one, otherwise downloads them, waiting up to WAITS x 5 minutes."""
    saved = list(x_brightdata.RECORDS_DIR.glob(f"*_{snapshot_id}.json.gz"))
    if saved:
        return json.loads(gzip.decompress(saved[0].read_bytes()))
    for i in range(1, WAITS + 1):
        try:
            return x_brightdata.download(snapshot_id)
        except TimeoutError:
            print(f"{snapshot_id} not ready after {5 * i} minutes", flush=True)
    raise TimeoutError(f"gave up on {snapshot_id}; run the script again later, it's already paid for")


def save_posts(conn, posts: list[dict]) -> tuple[int, int]:
    """Saves a job's posts to the database; returns how many were new and how many Bright Data couldn't get."""
    new = errors = 0
    for post in posts:
        if "error" in post:
            errors += 1
            print("WARNING Bright Data error:", post.get("input"), post["error"])
        else:
            new += db.insert_record(conn, x_brightdata.to_record(post), VERSION)
    conn.commit()
    return new, errors


def main() -> None:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    links = LINKS_FILE.read_text().split()
    with db.connect() as conn:
        jobs = load_jobs()
        for job in jobs:
            print("earlier job", job["snapshot"], "new rows, errors:", *save_posts(conn, get_posts(job["snapshot"])))
        sent = {link for job in jobs for link in job["links"]}
        saved = db.saved_ids(conn, "x", VERSION)
        todo = [link for link in links if link not in sent and link.split("/")[-1] not in saved][:limit]
        print(f"{len(links)} links, {len(todo)} to collect now, at most ${len(todo) * PRICE:.2f}")
        if not todo or input('type "yes" to go on: ').strip().lower() != "yes":
            return
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            snapshot = x_brightdata.trigger(batch)
            with JOBS_FILE.open("a") as f:
                f.write(json.dumps({"snapshot": snapshot, "links": batch}) + "\n")
            new, errors = save_posts(conn, get_posts(snapshot))
            print(f"{i + len(batch)}/{len(todo)} sent, {new} new rows, {errors} errors", flush=True)


if __name__ == "__main__":
    main()
