"""
Backfill: download Alpaca news one UTC day at a time and save the raw API responses.

Run from the repo root:

    uv run python -m news_terminal.backfill --dry-run                   # what would be fetched
    uv run python -m news_terminal.backfill --start 2020-03-16 --end 2020-03-18
    uv run python -m news_terminal.backfill                             # 2015-01-01 through yesterday

Each day becomes one file:

    data/raw/alpaca/news/YYYY/YYYY-MM-DD.json.gz

A day counts as done once its file exists, so rerunning the same command picks up where
it stopped and never refetches a finished day. Files are written to `.tmp` first and
renamed only when complete, so stopping with Ctrl+C is always safe.

Days are grouped by Alpaca's `updated_at` (that's what the API filters on), not by
publish time. Cleaning regroups articles by `created_at` into market sessions later.
Nothing here parses or cleans articles.
"""

from __future__ import annotations

import argparse
import gzip
import json
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

from news_terminal.sources.alpaca import (
    DEFAULT_MAX_PER_MINUTE,
    NEWS_URL,
    AlpacaClient,
    AlpacaError,
    window_params,
)

# backfill.py -> news_terminal (package) -> src -> news_terminal -> repo root
ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RAW_DIR = ROOT / "data" / "raw" / "alpaca" / "news"
DEFAULT_START = date(2015, 1, 1)  # earliest Alpaca news

# Bump this if the layout of the saved files ever changes.
FORMAT_VERSION = 1

# Several failed days in a row usually means something systemic (network down,
# API outage), so stop instead of burning through the whole date range.
MAX_CONSECUTIVE_FAILURES = 3

# Rough average from the coverage check, only used for the --dry-run estimate.
EST_PAGES_PER_DAY = 14

log = logging.getLogger("backfill")


# ----------------------------------------------------------------------
# Days and files
# ----------------------------------------------------------------------


def yesterday_utc() -> date:
    return datetime.now(timezone.utc).date() - timedelta(days=1)


def day_window(day: date) -> tuple[datetime, datetime]:
    """Midnight UTC on `day` to midnight UTC the next day."""
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return start, start + timedelta(days=1)


def day_path(raw_dir: Path, day: date) -> Path:
    return raw_dir / f"{day:%Y}" / f"{day.isoformat()}.json.gz"


def all_days(start: date, end: date) -> list[date]:
    """Every calendar day from start to end, both included."""
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def days_to_fetch(raw_dir: Path, start: date, end: date) -> list[date]:
    """Days in the range that don't have a finished file yet."""
    return [d for d in all_days(start, end) if not day_path(raw_dir, d).exists()]


def save_day(path: Path, record: dict) -> None:
    """Writes gzipped JSON to a .tmp file, then renames it, so a partial file never looks done."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)  # atomic on the same disk; overwrites a stale .tmp leftover too


# ----------------------------------------------------------------------
# Fetching
# ----------------------------------------------------------------------


def fetch_day(client: AlpacaClient, day: date) -> dict:
    """Downloads every page for one UTC day and wraps it with metadata."""
    start, end = day_window(day)
    fetched_at = datetime.now(timezone.utc)
    pages = client.fetch_window(start, end)
    return {
        "format_version": FORMAT_VERSION,
        "source": "alpaca",
        "endpoint": NEWS_URL,
        "day_utc": day.isoformat(),
        "window_filters_on": "updated_at",
        "params": window_params(start, end),
        "fetched_at_utc": fetched_at.isoformat(),
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "page_count": len(pages),
        "item_count": sum(len(p.get("news") or []) for p in pages),
        "pages": pages,
    }


def run(client: AlpacaClient, raw_dir: Path, days: list[date]) -> list[date]:
    """Fetches and saves each day in order. Returns the days that failed."""
    failed: list[date] = []
    consecutive_failures = 0
    total_items = 0
    started = time.monotonic()

    for i, day in enumerate(days, start=1):
        day_started = time.monotonic()
        try:
            record = fetch_day(client, day)
        except requests.HTTPError as exc:
            # 401/403/422 etc.: bad key or bad request. Every other day will fail the same way.
            log.error("%s: HTTP error %s; stopping (check the API key and params)", day, exc)
            raise
        except (AlpacaError, requests.RequestException, ValueError) as exc:
            # ValueError covers a response body that isn't valid JSON.
            failed.append(day)
            consecutive_failures += 1
            log.warning("%s: failed (%s); will be retried on the next run", day, exc)
            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                log.error("%d days failed in a row; stopping. Rerun later to resume.", consecutive_failures)
                break
            continue

        save_day(day_path(raw_dir, day), record)
        consecutive_failures = 0
        total_items += record["item_count"]

        elapsed = time.monotonic() - started
        eta_s = elapsed / i * (len(days) - i)
        log.info(
            "%s  pages=%3d items=%5d  %4.1fs | %d/%d days, %d items, %d requests, ETA %s",
            day,
            record["page_count"],
            record["item_count"],
            time.monotonic() - day_started,
            i,
            len(days),
            total_items,
            client.request_count,
            _fmt_duration(eta_s),
        )

    return failed


# ----------------------------------------------------------------------
# Command line
# ----------------------------------------------------------------------


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Download raw Alpaca news, one UTC day per file.")
    p.add_argument("--start", type=date.fromisoformat, default=DEFAULT_START, help="first day, YYYY-MM-DD (default 2015-01-01)")
    p.add_argument("--end", type=date.fromisoformat, default=None, help="last day, YYYY-MM-DD, included (default: yesterday UTC)")
    p.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR, help="where the day files go")
    p.add_argument("--max-per-minute", type=int, default=DEFAULT_MAX_PER_MINUTE, help="request rate cap (Alpaca allows 200)")
    p.add_argument("--limit-days", type=int, default=None, help="stop after this many days (for test runs)")
    p.add_argument("--newest-first", action="store_true", help="fetch the most recent days first")
    p.add_argument("--dry-run", action="store_true", help="show what would be fetched, send no requests")
    return p.parse_args(argv)


def setup_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(log_file, encoding="utf-8")],
    )


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    end = args.end or yesterday_utc()

    if end > yesterday_utc():
        raise SystemExit(f"--end {end} isn't finished yet (UTC); the latest allowed day is {yesterday_utc()}.")
    if args.start > end:
        raise SystemExit(f"--start {args.start} is after --end {end}.")

    raw_dir = args.raw_dir.resolve()
    setup_logging(raw_dir.parent / "backfill.log")

    days = days_to_fetch(raw_dir, args.start, end)
    already = len(all_days(args.start, end)) - len(days)
    if args.newest_first:
        days.reverse()
    if args.limit_days is not None:
        days = days[: args.limit_days]

    log.info("range %s..%s: %d days already saved, %d to fetch -> %s", args.start, end, already, len(days), raw_dir)

    if args.dry_run:
        est_minutes = len(days) * EST_PAGES_PER_DAY / args.max_per_minute
        log.info("dry run: about %d requests, roughly %s", len(days) * EST_PAGES_PER_DAY, _fmt_duration(est_minutes * 60))
        return 0
    if not days:
        log.info("nothing to do")
        return 0

    load_dotenv(ROOT / ".env")
    client = AlpacaClient.from_env(max_per_minute=args.max_per_minute)

    try:
        failed = run(client, raw_dir, days)
    except KeyboardInterrupt:
        log.warning("stopped by user; rerun the same command to resume")
        return 130

    if failed:
        log.warning("%d day(s) failed: %s ... rerun to retry them", len(failed), ", ".join(map(str, failed[:10])))
        return 1
    log.info("done: %d days fetched with %d requests", len(days), client.request_count)
    return 0


def _fmt_duration(seconds: float) -> str:
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m{s:02d}s"


if __name__ == "__main__":
    sys.exit(main())
