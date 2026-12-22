"""Finds market accounts to follow on X by looking at who a set of starting accounts follows (one-off tool, X's official API).
Input: STARTING accounts, X_BEARER_TOKEN from .env; output: raw API answers under data/raw/x/api/ and a ranked data/derived/x_candidates_v2_<time>.csv.

uv run python scripts/find_x_accounts.py lookup   # IDs and following counts of the starting accounts, 1 cent each
uv run python scripts/find_x_accounts.py pull     # shows the cost, waits for "yes", then saves each following list
uv run python scripts/find_x_accounts.py rank     # free: counts the saved lists and writes the CSV"""
import csv
import json
import os
import sys
import time

from datetime import datetime, timezone
from math import sqrt
from pathlib import Path

import requests

from dotenv import load_dotenv

from news_terminal.store.raw import RAW_DIR, save_raw

API = "https://api.x.com/2"
API_DIR = RAW_DIR / "x" / "api"
OUT_DIR = Path("data/derived")
PRICE = 0.01           # USD per account returned
MAX_COST_USD = 40      # for everything saved under API_DIR together, not per run
# MIN_OVERLAP = 3      # v1: left only 24 names from 8 lists
MIN_OVERLAP = 2        # v2: main list: followed by at least this many starting accounts...
MIN_AREAS = 2          # ...from at least this many areas
MIN_SPECIALIST = 2     # specialist list: followed by at least this many from one area
USER_FIELDS = "created_at,description,protected,public_metrics,verified_type"

STARTING = {
    "AdamMancini4": "trading",
    "spotgamma": "trading",
    "LindaRaschke": "trading",
    "NickTimiraos": "macro",
    "dampedspring": "macro",
    "MikeZaccardi": "macro",
    "TheStalwart": "macro",
    "lisaabramowicz1": "macro",
    "JavierBlas": "energy",
    "Rory_Johnston": "energy",
    "AnaSwanson": "trade",
    "ChadBown": "trade",
    "dylan522p": "tech",
    "dnystedt": "tech",
    "markgurman": "tech",
    "josh_wingrove": "white_house",
    "JenniferJJacobs": "white_house",
    "EamonJavers": "white_house",
}

MY_LIST = """WSJ business FT CNBC ReutersBiz DeItaone LiveSquawk financialjuice federalreserve BLS_gov NickTimiraos lisaabramowicz1
TheStalwart JavierBlas AnaSwanson biancoresearch BobEUnlimited dampedspring Claudia_Sahm jasonfurman AnnaEconomist elerianm
LizAnnSonders EconguyRosie RyanDetrick MikeZaccardi AdamMancini4 jam_croissant spotgamma donnelly_brent Ksidiii PeterLBrandt
LindaRaschke""".lower().split()


def spent() -> float:
    """Returns the most we can have been billed so far: every account in every saved answer (X bills a repeat within a day only once)."""
    return PRICE * sum(len(json.loads(f.read_bytes()).get("data", [])) for f in API_DIR.rglob("*.json"))


def get(path: str, params: dict, most: int) -> bytes:
    """Asks the API for at most `most` accounts and returns the raw answer; stops if that could pass MAX_COST_USD, waits out rate limits, retries server errors 3 times."""
    if spent() + most * PRICE > MAX_COST_USD + 1e-9:
        raise SystemExit(f"STOP: spent up to ${spent():.2f}, this request could cost ${most * PRICE:.2f}, limit ${MAX_COST_USD}")
    headers = {"Authorization": f"Bearer {os.getenv('X_BEARER_TOKEN')}"}
    errors = 0
    while True:
        r = requests.get(API + path, params=params, headers=headers, timeout=60)
        if r.status_code == 429:
            wait = max(int(r.headers.get("x-rate-limit-reset", time.time() + 60)) - time.time(), 0) + 2
            print(f"rate limit, waiting {wait:.0f} s")
            time.sleep(wait)
        elif r.status_code >= 500 and errors < 3:
            errors += 1
            time.sleep(5 * errors)
        elif r.status_code != 200:
            raise SystemExit(f"STOP: X answered {r.status_code}: {r.text[:500]}")
        else:
            return r.content


def load_users() -> dict[str, dict]:
    """Returns the looked-up starting accounts from the saved answers, keyed by lowercase handle."""
    users = {}
    for f in sorted((API_DIR / "lookup").glob("*.json")):
        for user in json.loads(f.read_bytes()).get("data", []):
            users[user["username"].lower()] = user
    return users


def lookup() -> None:
    """Looks up the starting accounts not saved yet, then prints how many accounts each one follows."""
    missing = [h for h in STARTING if h.lower() not in load_users()]
    if missing:
        data = get("/users/by", {"usernames": ",".join(missing), "user.fields": USER_FIELDS}, len(missing))
        save_raw(API_DIR / "lookup" / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json", data)
    users = load_users()
    for handle, area in STARTING.items():
        user = users.get(handle.lower())
        if user is None:
            print(f"{area:12} {handle:16} NOT FOUND")
            continue
        m = user["public_metrics"]
        print(f"{area:12} {handle:16} follows {m['following_count']:>6,}  followers {m['followers_count']:>9,}  {user['name']} | {user['description'][:90]!r}")
    print(f"spent so far: at most ${spent():.2f}")


def pages(handle: str) -> list[dict]:
    """Returns the saved pages of an account's following list, in order."""
    folder = API_DIR / "following" / handle.lower()
    return [json.loads(f.read_bytes()) for f in sorted(folder.glob("*.json"))]


def is_complete(handle: str) -> bool:
    """True if the last saved page says there is no next page."""
    saved = pages(handle)
    return bool(saved) and "next_token" not in saved[-1].get("meta", {})


def pick(users: dict[str, dict], budget: float) -> list[str]:
    """Chooses whose lists to pull: first the shortest list in each area, then the shortest of the rest, as long as the total fits the budget."""
    size = {h: users[h.lower()]["public_metrics"]["following_count"] for h in STARTING
            if h.lower() in users and not users[h.lower()].get("protected")}
    shortest = sorted(size, key=size.get)
    first = [h for i, h in enumerate(shortest) if STARTING[h] not in [STARTING[s] for s in shortest[:i]]]
    picked = []
    for h in first + [h for h in shortest if h not in first]:
        if (sum(size[p] for p in picked) + size[h]) * PRICE <= budget + 1e-9:
            picked.append(h)
    return picked


def fetch_following(handle: str, user: dict) -> None:
    """Saves an account's following list page by page, continuing after the last page already saved, and warns if it comes back over 5% short."""
    total = user["public_metrics"]["following_count"]
    while not is_complete(handle):
        saved = pages(handle)
        params = {"max_results": 1000, "user.fields": USER_FIELDS}
        if saved:
            params["pagination_token"] = saved[-1]["meta"]["next_token"]
        have = sum(len(p.get("data", [])) for p in saved)
        data = get(f"/users/{user['id']}/following", params, min(1000, max(total - have, 1)))
        save_raw(API_DIR / "following" / handle.lower() / f"{len(saved):03}.json", data)
    got = sum(len(p.get("data", [])) for p in pages(handle))
    print(handle, got, "of", total)
    if got < 0.95 * total:
        print("WARNING short list:", handle)


def pull() -> None:
    """Shows which lists fit the budget and what they cost, and saves them after a typed yes."""
    users = load_users()
    done = [h for h in STARTING if is_complete(h)]
    lookup_cost = PRICE * len(users)
    picked = pick(users, MAX_COST_USD - lookup_cost)
    cost = PRICE * sum(users[h.lower()]["public_metrics"]["following_count"] for h in picked if h not in done)
    for h in STARTING:
        print(f"{STARTING[h]:12} {h:16}", "saved" if h in done else "PULL" if h in picked else "skip")
    print(f"this run: at most ${cost:.2f}; spent so far: at most ${spent():.2f}; limit ${MAX_COST_USD}")
    if input('type "yes" to go on: ').strip().lower() != "yes":
        raise SystemExit("nothing pulled")
    for h in picked:
        fetch_following(h, users[h.lower()])


def score(lists: dict[str, list[dict]]) -> list[dict]:
    """Counts who the starting accounts follow and returns the rows that make the main or specialist list, best first.
    `score` adds sqrt(100 / list length) per follower: 1.0 from someone who follows 100 accounts, 0.32 from someone who follows 1,000."""
    people, followed_by = {}, {}
    for handle, users in lists.items():
        for user in users:
            people[user["id"]] = user
            followed_by.setdefault(user["id"], []).append(handle)
    rows = []
    for id, by in followed_by.items():
        areas = [STARTING[h] for h in by]
        if len(by) >= MIN_OVERLAP and len(set(areas)) >= MIN_AREAS:
            kind = "main"
        elif max(areas.count(a) for a in areas) >= MIN_SPECIALIST:
            kind = "specialist"
        else:
            continue
        user, m = people[id], people[id]["public_metrics"]
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(user["created_at"])).days or 1
        rows.append({
            "list": kind,
            "handle": user["username"],
            "name": user["name"],
            "area_count": len(set(areas)),
            "overlap_count": len(by),
            "score": round(sum(sqrt(100 / len(lists[h])) for h in by), 2),
            "areas": " ".join(sorted(set(areas))),
            "followed_by": " ".join(by),
            "followers": m["followers_count"],
            "following": m["following_count"],
            "lifetime_posts_per_day": round(m.get("post_count", m.get("tweet_count", 0)) / age, 1),   # includes replies and reposts
            "already_on_my_list": user["username"].lower() in MY_LIST,
            "bio": " ".join(user.get("description", "").split()),
            "profile_link": f"https://x.com/{user['username']}",
        })
    return sorted(rows, key=lambda r: (r["list"], -r["area_count"], -r["score"], r["followers"]))


def rank() -> None:
    """Scores the complete saved lists, writes the CSV and prints the top 40."""
    lists = {h: [u for p in pages(h) for u in p.get("data", [])] for h in STARTING if is_complete(h)}
    rows = score(lists)
    if not rows:
        raise SystemExit("no candidates: pull the lists first")
    out = OUT_DIR / f"x_candidates_v2_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:   # -sig so Excel reads the emoji right
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    for r in rows[:40]:
        print(f"{r['area_count']} areas  {r['overlap_count']:>2} follow  {r['score']:>5}  {'*' if r['already_on_my_list'] else ' '} {r['handle']:16} {r['name']}")
    print(sum(r["list"] == "main" for r in rows), "main,", sum(r["list"] == "specialist" for r in rows), "specialist ->", out)


if __name__ == "__main__":
    load_dotenv()
    sys.stdout.reconfigure(encoding="utf-8")
    {"lookup": lookup, "pull": pull, "rank": rank}[sys.argv[1]]()
