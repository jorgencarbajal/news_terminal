"""Hourly phone report: new rows per source since the last report, plus problem flags (failed pollers, quiet sources, empty bodies).
Input: the articles table, systemctl, data/raw/; output: one ntfy.sh message and data/state/last_report.txt."""
import os
import subprocess
import psycopg
import requests

from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from news_terminal.store import db

STATE_FILE = Path("data/state/last_report.txt")
RAW_DIR = Path("data/raw")
NY = ZoneInfo("America/New_York")

# v1: POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr"]
# v2: adds poll-bloomberg
# POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr", "poll-bloomberg"]
# v3: adds poll-ecb
# POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr", "poll-bloomberg", "poll-ecb"]
# v4: adds poll-boe
# POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr", "poll-bloomberg", "poll-ecb", "poll-boe"]
# v5: adds poll-boj
# POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr", "poll-bloomberg", "poll-ecb", "poll-boe", "poll-boj"]
# v6: adds poll-fed-regional
# POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr", "poll-bloomberg", "poll-ecb", "poll-boe", "poll-boj", "poll-fed-regional"]
# v7: adds poll-treasury
# POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr", "poll-bloomberg", "poll-ecb", "poll-boe", "poll-boj", "poll-fed-regional", "poll-treasury"]
# v8: adds poll-fred
# POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr", "poll-bloomberg", "poll-ecb", "poll-boe", "poll-boj", "poll-fed-regional", "poll-treasury", "poll-fred"]
# v9: adds poll-refunding
# POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr", "poll-bloomberg", "poll-ecb", "poll-boe", "poll-boj", "poll-fed-regional", "poll-treasury", "poll-fred", "poll-refunding"]
# v10: adds poll-x
POLLERS = ["poll-fed", "poll-cnbc", "poll-whitehouse", "poll-fedreg", "poll-truthsocial", "poll-edgar", "poll-ustr", "poll-bloomberg", "poll-ecb", "poll-boe", "poll-boj", "poll-fed-regional", "poll-treasury", "poll-fred", "poll-refunding", "poll-x"]
QUIET_LIMITS = {
    "cnbc": timedelta(hours=6),
    "whitehouse": timedelta(days=2),
    "fed_board": timedelta(days=7),
    "fedreg": timedelta(days=7),
    "fedreg_pi": timedelta(days=7),
    "truthsocial": timedelta(days=3),
    "edgar_8k": timedelta(days=4),
    "ustr": timedelta(days=7),
    "bloomberg": timedelta(hours=6),
    "ecb": timedelta(days=14),
    "boe": timedelta(days=14),
    "boj": timedelta(days=30),
    "fedr_ny": timedelta(days=30),
    "fedr_dallas": timedelta(days=45),
    "fedr_richmond": timedelta(days=60),
    "fedr_sf": timedelta(days=180),
    "treasury_yc": timedelta(days=5),
    "treasury_auctions": timedelta(days=5),
    "fred": timedelta(days=4),
    "treasury_qr": timedelta(days=100),
    "x": timedelta(hours=12),   # longest silence across the 14 accounts, Dec 8-21, 2026: 5.5 hours
}
# v1: FEED_ONLY = ["cnbc"]
# v2: adds bloomberg (headline and summary only)
# FEED_ONLY = ["cnbc", "bloomberg"]
# v3: adds x (about 1 post in 150 is only a link, with no text)
FEED_ONLY = ["cnbc", "bloomberg", "x"]


def read_since(now: datetime) -> datetime:
    """
    time of the last report, or one hour before now on the first run
    """
    if STATE_FILE.exists():
        return datetime.fromisoformat(STATE_FILE.read_text().strip())
    return now - timedelta(hours=1)


def write_since(now: datetime) -> None:
    """
    save the time of this report, so the next one counts from here
    """
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(now.isoformat())


def source_stats(conn: psycopg.Connection, since: datetime) -> list[tuple]:
    """
    one row per source: (source, total, new, newest collected_at, new empty bodies)
    """
    # v1: articles only
    # return conn.execute(
    #     """
    #     SELECT source,
    #            count(*),
    #            count(*) FILTER (WHERE collected_at > %(since)s),
    #            max(collected_at),
    #            count(*) FILTER (WHERE collected_at > %(since)s AND body = '')
    #     FROM articles
    #     GROUP BY source
    #     ORDER BY source
    #     """,
    #     {"since": since},
    # ).fetchall()
    # v2: also counts the number tables (observations by source, auctions as one source); they have no body, so empty = 0
    return conn.execute(
        """
        SELECT source,
               count(*),
               count(*) FILTER (WHERE collected_at > %(since)s),
               max(collected_at),
               count(*) FILTER (WHERE collected_at > %(since)s AND body = '')
        FROM articles
        GROUP BY source
        UNION ALL
        SELECT source, count(*), count(*) FILTER (WHERE collected_at > %(since)s), max(collected_at), 0
        FROM observations
        GROUP BY source
        UNION ALL
        SELECT 'treasury_auctions', count(*), count(*) FILTER (WHERE collected_at > %(since)s), max(collected_at), 0
        FROM auctions
        HAVING count(*) > 0
        ORDER BY 1
        """,
        {"since": since},
    ).fetchall()


def failed_pollers() -> list[str]:
    """
    pollers whose last run crashed; empty on the laptop, which has no systemctl
    """
    failed = []
    for name in POLLERS:
        try:
            result = subprocess.run(["systemctl", "is-failed", "--quiet", name])
        except FileNotFoundError:
            return []
        if result.returncode == 0:
            failed.append(name)
    return failed


def raw_sizes() -> dict[str, float]:
    """
    size of each data/raw/<source> folder in MB, for the nightly report
    """
    sizes = {}
    for folder in sorted(RAW_DIR.iterdir()):
        if folder.is_dir():
            total = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
            sizes[folder.name] = round(total / 1_000_000, 1)
    return sizes


def db_size(conn: psycopg.Connection) -> float:
    """
    size of the connected database in MB, for the nightly report
    """
    size = conn.execute("SELECT pg_database_size(current_database())").fetchone()[0]
    return round(size / 1_000_000, 1)


def build_message(stats: list[tuple], failed: list[str], now: datetime, nightly: str = "") -> tuple[str, str, int]:
    """
    turn the stats into (title, body, priority); problem lines go first and raise the priority
    """
    problems = [f"FAILED {name}" for name in failed]
    lines = []
    total_new = 0

    for source, total, new, newest, empty in stats:
        total_new += new
        lines.append(f"{source}  +{new}  (total {total})")
        limit = QUIET_LIMITS.get(source)
        if limit and now - newest > limit:
            hours = int((now - newest).total_seconds() // 3600)
            problems.append(f"QUIET {source}: nothing new for {hours}h")
        if empty and source not in FEED_ONLY:
            problems.append(f"EMPTY {source}: {empty} new rows with no body")

    clock = now.astimezone(NY).strftime("%H:%M")
    if problems:
        title = f"PROBLEM: {problems[0]}"
        priority = 4
    else:
        title = f"{clock} +{total_new}"
        priority = 2
    body = "\n".join(problems + lines)
    if nightly:
        body += "\n\n" + nightly
    return title, body, priority


def nightly_text(day_stats: list[tuple], db_mb: float, raw: dict[str, float]) -> str:
    """
    midnight extras: the day's new rows per source, database size, raw folder sizes
    """
    lines = ["Day:"]
    for source, _, new, _, _ in day_stats:
        lines.append(f"{source}  +{new}")
    lines.append(f"Database: {db_mb} MB")
    lines.append("Raw files:")
    for name, mb in raw.items():
        lines.append(f"{name}  {mb} MB")
    return "\n".join(lines)


def send(title: str, body: str, priority: int) -> None:
    """
    post one message to the ntfy topic; raises if it fails
    """
    response = requests.post(
        f"https://ntfy.sh/{os.environ['NTFY_TOPIC']}",
        data=body.encode("utf-8"),
        headers={"Title": title, "Priority": str(priority)},
        timeout=10,
    )
    response.raise_for_status()


if __name__ == "__main__":
    now = datetime.now(timezone.utc)
    since = read_since(now)
    failed = failed_pollers()

    with db.connect() as conn:
        stats = source_stats(conn, since)
        nightly = ""

        if now.astimezone(NY).hour == 0:
            day_start = (now.astimezone(NY) - timedelta(hours=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            nightly = nightly_text(source_stats(conn, day_start), db_size(conn), raw_sizes())

    title, body, priority = build_message(stats, failed, now, nightly)

    try:
        send(title, body, priority)

    except requests.RequestException as e:
        print("WARNING ntfy post failed:", type(e).__name__)
        raise SystemExit(1)

    write_since(now)
    print(title)