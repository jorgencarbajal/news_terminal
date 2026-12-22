"""One polling pass for X: crawl each account's timeline for new post links, collect them through Bright Data and save the new posts.
Input: HANDLES, the logged-in crawler and Bright Data; output: new rows in articles, unfinished jobs and failed links in data/state/x_jobs.json, plus a line in data/state/x_gaps.txt for each possible gap."""
import json
import random

from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

from news_terminal.sources import x_brightdata, x_crawler
from news_terminal.store import db

VERSION = "x_v1"
# v1: HANDLES = ["DeItaone", "NickTimiraos"]
# v2: the 14 trial accounts (picked 2026-12-21, about 370 posts a day)
HANDLES = [
    "financialjuice",   # headlines
    "LiveSquawk",       # headlines
    "DeItaone",         # headlines
    "ReutersBiz",       # business news
    "NickTimiraos",     # Fed reporter
    "BobEUnlimited",    # economy and markets
    "elerianm",         # economy and markets
    "WarrenPies",       # S&P 500 and the Fed
    "RyanDetrick",      # stock market stats
    "sentimentrader",   # market statistics
    "jukan05",          # chips and AI
    "JavierBlas",       # oil and commodities
    "Brad_Setser",      # trade and the dollar
    "josh_wingrove",    # White House
]
GAPS_FILE = Path("data/state/x_gaps.txt")
STATE_FILE = Path("data/state/x_jobs.json")
JOB_TRIES = 4    # runs that wait for a slow job before its links are sent again
LINK_TRIES = 3   # times a link is sent before we give up on it (e.g. a deleted post)


def load_state() -> dict:
    """Returns the jobs not collected yet, and how many times each failed link was tried."""
    return json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {"jobs": [], "failed": {}}


def save_state(state: dict) -> None:
    """Saves the unfinished jobs and failed links for the next run."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=1))


def crawl(newest: dict[str, int | None]) -> tuple[list[str], list[str]]:
    """Reads each account's timeline down to its newest saved post; returns the new links and the accounts that failed."""
    links = []
    failed = []
    with sync_playwright() as p:
        context = x_crawler.open_browser(p)
        page = context.new_page()
        for handle in random.sample(HANDLES, len(HANDLES)):
            try:
                new, reached = x_crawler.fetch_links(page, handle, newest[handle])
            except Exception as e:
                print("WARNING crawl failed:", handle, e)
                failed.append(handle)
                continue
            print(handle, len(new), "new links")
            links += [link for link, posted in new]
            if not reached:
                print("WARNING possible gap:", handle)
                GAPS_FILE.parent.mkdir(parents=True, exist_ok=True)
                with GAPS_FILE.open("a") as f:
                    f.write(f"{datetime.now(timezone.utc).isoformat()} {handle}\n")
            page.wait_for_timeout(random.randint(3_000, 9_000))
        x_crawler.save_cookies(context)
    return links, failed


def links_to_send(links: list[str], state: dict) -> list[str]:
    """The new links plus the failed ones worth another try, without those already in a job or given up on."""
    waiting = {link for job in state["jobs"] for link in job["links"]}
    return [link for link in dict.fromkeys(links + list(state["failed"]))
            if link not in waiting and state["failed"].get(link, 0) < LINK_TRIES]


def save_posts(posts: list[dict]) -> set[str]:
    """Saves a job's posts to the database; returns the IDs that are now saved."""
    done = set()
    with db.connect() as conn:
        for post in posts:
            if "error" in post:
                print("WARNING Bright Data error:", post.get("input"), post["error"])
                continue
            try:
                record = x_brightdata.to_record(post)
            except Exception as e:
                print("WARNING could not read post:", post.get("url"), repr(e))
                continue
            if db.insert_record(conn, record, VERSION):
                print("saved:", record.headline)
            done.add(record.source_id)
    return done


def collect(state: dict) -> bool:
    """Collects every unfinished job, keeping the slow ones for the next run; returns False if a job failed or was slow twice."""
    ok = True
    for job in list(state["jobs"]):
        try:
            posts = x_brightdata.download(job["snapshot"])
        except Exception as e:
            print("WARNING job not collected:", job["snapshot"], repr(e))
            job["tries"] += 1
            ok = ok and job["tries"] < 2 and not isinstance(e, RuntimeError)
            if job["tries"] >= JOB_TRIES or isinstance(e, RuntimeError):   # RuntimeError = Bright Data says the job failed
                state["jobs"].remove(job)
                for link in job["links"]:
                    state["failed"].setdefault(link, 0)   # sent again next run; not the link's fault, so no try counted
            save_state(state)
            continue
        done = save_posts(posts)
        state["jobs"].remove(job)
        for link in job["links"]:
            if link.split("/")[-1] in done:
                state["failed"].pop(link, None)
            else:
                state["failed"][link] = state["failed"].get(link, 0) + 1
                print("WARNING post not collected, try", state["failed"][link], "of", LINK_TRIES, link)
        save_state(state)
    return ok


def main() -> None:
    state = load_state()
    with db.connect() as conn:   # closed again before the slow part, so a Postgres restart during the crawl does no harm
        newest = {handle: db.newest_x_id(conn, handle) for handle in HANDLES}
    links, failed = crawl(newest)
    send = links_to_send(links, state)
    if send:
        state["jobs"].append({"snapshot": x_brightdata.trigger(send), "links": send, "tries": 0})
        save_state(state)
    if not collect(state) or failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
