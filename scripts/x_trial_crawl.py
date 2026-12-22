"""One-off: slowly crawls the X trial candidates back to SINCE, so posts per day, overlap and topics can be measured from the saved pages (no Bright Data).
Input: ACCOUNTS (or handles given as arguments) and the logged-in crawler; output: gzipped pages under data/raw/x/trial/<handle>/ and a line per finished account in data/state/x_trial_done.txt.
Stop it any time: a rerun skips the finished accounts. It stops by itself if X shows a login page or an error."""
import ctypes
import gzip
import random
import sys

from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from news_terminal.sources import x_crawler
from news_terminal.store.raw import RAW_DIR, save_raw

SINCE = "2026-12-08T05:00:00"   # midnight New York, in UTC like the post times on the page
TRIAL_DIR = RAW_DIR / "x" / "trial"
DONE_FILE = Path("data/state/x_trial_done.txt")
MAX_SCROLLS = 300

HEADLINE = ["DeItaone", "financialjuice", "LiveSquawk", "ReutersBiz"]
REGULAR = """federalreserve SecScottBessent NickTimiraos josh_wingrove JavierBlas jasonfurman AnnaEconomist Claudia_Sahm Brad_Setser
biancoresearch BobEUnlimited dampedspring WarrenPies LizAnnSonders RyanDetrick sentimentrader AdamMancini4 LindaRaschke spotgamma
jam_croissant SemiAnalysis_ Ksidiii MarkNewtonCMT greg_ip GavinSBaker Rory_Johnston sdonnan EamonJavers""".split()


def crawl_order() -> list[str]:
    """Shuffles the accounts and spreads the headline ones evenly between the regular ones."""
    order = random.sample(REGULAR, len(REGULAR))
    step = len(order) // len(HEADLINE)
    for i, handle in enumerate(random.sample(HEADLINE, len(HEADLINE))):
        order.insert(i * (step + 1) + step // 2, handle)
    return order


def read_page(html: str, handle: str) -> tuple[set[str], list[str]]:
    """Returns the links of all posts on the page, and the times of the account's own posts in page order (no pinned posts or reposts)."""
    links, own = set(), []
    for article in BeautifulSoup(html, "html.parser").select('article[data-testid="tweet"]'):
        time = article.find("time")
        if time is None:
            continue
        href = time.find_parent("a")["href"]
        links.add(href)
        if href.split("/")[1].lower() == handle.lower() and not article.select_one('[data-testid="socialContext"]'):
            own.append(time["datetime"])
    return links, own


def past_since(own: list[str]) -> bool:
    """True once the last 3 own posts on the page are all older than SINCE; one old post isn't enough, since a thread can show an old parent post."""
    return len(own) >= 3 and all(t < SINCE for t in own[-3:])


def crawl(page, handle: str) -> str:
    """Scrolls one timeline back to SINCE, saving every page, and returns how it ended: reached, end (nothing new loads) or max."""
    page.goto(f"https://x.com/{handle}", wait_until="domcontentloaded")
    page.wait_for_selector('article[data-testid="tweet"]', timeout=30_000)
    page.wait_for_timeout(random.randint(2_000, 5_000))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    seen, still = set(), 0
    for i in range(MAX_SCROLLS):
        if "/login" in page.url or "/i/flow" in page.url or "/account/access" in page.url:
            raise RuntimeError("X asked to log in or verify: " + page.url)
        html = page.content()
        save_raw(TRIAL_DIR / handle / f"{stamp}_{i:03}.html.gz", gzip.compress(html.encode("utf-8")))
        links, own = read_page(html, handle)
        if past_since(own):
            return "reached"
        still = 0 if links - seen else still + 1
        seen |= links
        if still and page.get_by_text("Something went wrong").count():
            raise RuntimeError("X showed an error while scrolling")
        if still == 6:
            return "end"
        page.mouse.wheel(0, random.randint(1_800, 3_200))
        page.wait_for_timeout(random.randint(3_000, 8_000))
    return "max"


def main() -> None:
    DONE_FILE.parent.mkdir(parents=True, exist_ok=True)
    done = {line.split()[0] for line in DONE_FILE.read_text().splitlines()} if DONE_FILE.exists() else set()
    todo = [h for h in sys.argv[1:] or crawl_order() if h not in done]
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)   # keeps Windows awake while this runs (closing the lid still sleeps)
    with sync_playwright() as p:
        context = x_crawler.open_browser(p)
        page = context.new_page()
        for i, handle in enumerate(todo):
            if i:
                page.wait_for_timeout(random.randint(60_000, 180_000))
            try:
                ended = crawl(page, handle)
            except Exception as e:
                page.screenshot(path=f"data/state/x_fail_{handle}.png")
                print(f"STOPPED at {handle}: {type(e).__name__} {str(e)[:200]}", flush=True)
                raise SystemExit(1)
            x_crawler.save_cookies(context)
            with DONE_FILE.open("a") as f:
                f.write(f"{handle} {ended} {datetime.now(timezone.utc).isoformat()}\n")
            print(f"{datetime.now():%H:%M} {i + 1}/{len(todo)} {handle} {ended} {len(list((TRIAL_DIR / handle).glob('*.gz')))} pages", flush=True)


if __name__ == "__main__":
    main()
