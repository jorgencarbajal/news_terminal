"""One-off: turns the saved X trial pages into one line per post.
Input: data/raw/x/trial/<handle>/*.html.gz; output: data/derived/x_trial_posts_v1.jsonl (own posts and quote posts since SINCE)."""
import gzip
import json
import os

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from bs4 import BeautifulSoup

from x_trial_crawl import SINCE, TRIAL_DIR

OUT = Path("data/derived/x_trial_posts_v1.jsonl")


def parse_file(path: Path) -> dict[str, dict]:
    """Returns the account's own posts on one page, keyed by post ID (no ads, pinned posts or reposts)."""
    handle, posts = path.parent.name, {}
    for a in BeautifulSoup(gzip.decompress(path.read_bytes()), "html.parser").select('article[data-testid="tweet"]'):
        time = a.find("time")
        if time is None or a.select_one('[data-testid="socialContext"]'):
            continue
        href = time.find_parent("a")["href"]
        if href.split("/")[1].lower() != handle.lower():
            continue
        texts = [t.get_text() for t in a.select('[data-testid="tweetText"]')]
        times = a.find_all("time")
        own = a.select_one('[data-testid="tweetText"]')
        quote = len(times) > 1
        if quote and own is not None and own.sourceline is not None and own in times[1].find_all_next(attrs={"data-testid": "tweetText"}):
            own = None   # the only text belongs to the quoted post
        posts[href.split("/")[3]] = {
            "handle": handle, "id": href.split("/")[3], "time": time["datetime"],
            "text": own.get_text() if own else "", "quoted": " ".join(texts[1:] if own else texts) if quote else "",
            "is_quote": quote, "cut": a.select_one('[data-testid="tweet-text-show-more-link"]') is not None,
            "photo": a.select_one('[data-testid="tweetPhoto"]') is not None, "video": a.select_one('[data-testid="videoPlayer"], [data-testid="videoComponent"]') is not None,
            "card": (c.get_text(" ")[:200] if (c := a.select_one('[data-testid="card.wrapper"]')) else ""),
        }
    return posts


if __name__ == "__main__":
    files = sorted(TRIAL_DIR.glob("*/*.html.gz"))
    posts = {}
    with ProcessPoolExecutor(max(os.cpu_count() // 2, 1)) as pool:
        for page in pool.map(parse_file, files, chunksize=8):
            posts.update(page)
    rows = sorted((p for p in posts.values() if p["time"] >= SINCE), key=lambda p: (p["handle"].lower(), p["time"]))
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    print(len(files), "pages,", len(rows), "posts ->", OUT)
