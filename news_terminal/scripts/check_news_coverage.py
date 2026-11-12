# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "requests",
#     "python-dotenv",
#     "holidays",
#     "tzdata",
# ]
# ///
"""
Coverage check: does a news source have enough macro / market-wide headlines per
trading session to support daily clustering?

Run from the repo root:

    uv run news_terminal/scripts/check_news_coverage.py

For each test day it pulls all news in the session window (4:00 pm ET on the
previous trading day -> 4:00 pm ET on the day), caches the raw JSON under
data/raw/coverage_check/<source>/<date>.json, labels each headline macro or not,
prints a coverage table, and writes a CSV of samples for hand-checking.

Sources are skipped when their API keys are missing from the environment / .env.
Nothing here touches Postgres or the main pipeline.
"""

from __future__ import annotations

import csv
import html
import importlib.util
import json
import os
import random
import re
import statistics
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import holidays
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "coverage_check"
RULES_PATH = ROOT / "news_terminal" / "src" / "news_terminal" / "rules.py"

ET = ZoneInfo("America/New_York")
SESSION_CLOSE_HOUR = 16

SHOCK_DAYS = (
    date(2020, 3, 16),
    date(2023, 3, 10),
    date(2023, 3, 13),
    date(2025, 4, 3),
    date(2025, 4, 4),
    date(2025, 4, 7),
    date(2025, 4, 9),
)
CONTROL_DAYS = (
    date(2019, 7, 17),
    date(2021, 8, 11),
    date(2024, 6, 12),
)

MACRO_SAMPLE_SIZE = 25
NON_MACRO_SAMPLE_SIZE = 10

# rules.py scores noise 0-100; earnings/noise headlines start at 84 and
# keyword-free company headlines at 68, so 80 drops the clear noise only.
NOISE_THRESHOLD = 80

# Benzinga channel names (from /api/v2.1/news/channels) treated as macro.
MACRO_CHANNELS = frozenset(
    {
        "Economics",
        "Econ #s",
        "Federal Reserve",
        "Macro Economic Events",
        "Macro Notification",
        "Treasuries",
        "Bonds",
        "Forex",
        "Commodities",
        "Futures",
        "Government",
        "Politics",
        "Global",
        "Eurozone",
        "Emerging Markets",
        "Market Summary",
        "Pre-Market Outlook",
        "Retail Sales",
        "Broad U.S. Equity ETFs",
    }
)

INDEX_ETFS = frozenset({"SPY", "QQQ", "DIA", "IWM"})

# Hand-written pattern (no re.escape) so literal hyphens stay as "-".
MACRO_KEYWORDS = re.compile(
    r"\b(?:"
    r"fed|federal reserve|fomc|powell|central banks?|ecb|boj|bank of england|"
    r"rate cuts?|rate hikes?|interest rates?|rates|"
    r"cpi|ppi|pce|inflation|deflation|stagflation|"
    r"jobs report|nonfarm|payrolls?|unemployment|jobless claims|labor market|gdp|"
    r"tariffs?|trade war|sanctions|recession|stimulus|debt ceiling|shutdown|"
    r"treasury|treasuries|yields?|bonds?|credit spreads?|"
    r"banks?|banking|bank run|fdic|"
    r"vix|volatility|s&p 500|s&p|russell 2000|wall street|stock market|"
    # Bare "nasdaq"/"dow" hit exchange tags ("NASDAQ: PFE") and Dow Inc.,
    # so only index phrases count.
    r"the dow|dow jones|nasdaq composite|nasdaq 100|"
    r"(?:dow|nasdaq) (?:futures|up|down|gains?|falls?|drops?|rises?|slips?|jumps?|"
    r"surges?|tumbles?|sheds?|plunges?|sinks?|rall(?:y|ies)|climbs?|slides?)|"
    r"sell-off|selloff|crash|bear market|circuit breaker|"
    r"oil|crude|opec|dollar|geopolitical"
    r")\b",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# Standard article record (shape the future source adapters will return)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Article:
    source: str
    source_id: str
    headline: str
    summary: str
    url: str
    published_at: datetime | None  # UTC
    updated_at: datetime | None  # UTC
    channels: tuple[str, ...]
    symbols: tuple[str, ...]


@dataclass(frozen=True)
class Session:
    day: date
    start_utc: datetime
    end_utc: datetime


@dataclass(frozen=True)
class Source:
    name: str
    env_vars: tuple[str, ...]
    fetch_window: Callable[[datetime, datetime], list[dict]]
    parse_pages: Callable[[list[dict]], list[Article]]
    fetch_earliest: Callable[[], Article | None]


# --------------------------------------------------------------------------
# Sessions
# --------------------------------------------------------------------------


def previous_trading_day(day: date) -> date:
    nyse = holidays.financial_holidays("NYSE", years=range(day.year - 1, day.year + 1))
    prev = day - timedelta(days=1)
    while prev.weekday() >= 5 or prev in nyse:
        prev -= timedelta(days=1)
    return prev


def session_for(day: date) -> Session:
    def close(d: date) -> datetime:
        return datetime(d.year, d.month, d.day, SESSION_CLOSE_HOUR, tzinfo=ET).astimezone(timezone.utc)

    return Session(day=day, start_utc=close(previous_trading_day(day)), end_utc=close(day))


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------


def get_json(url: str, params: dict, headers: dict | None = None, retries: int = 4) -> object:
    for attempt in range(retries):
        resp = requests.get(url, params=params, headers=headers, timeout=60)
        if resp.status_code == 429 or resp.status_code >= 500:
            time.sleep(2**attempt)
            continue
        resp.raise_for_status()
        return resp.json()
    resp.raise_for_status()
    raise RuntimeError(f"giving up on {url} after {retries} attempts (status {resp.status_code})")


def to_utc(value: datetime | None) -> datetime | None:
    return value.astimezone(timezone.utc) if value else None


def clean_text(value: str | None) -> str:
    return html.unescape(value or "").strip()


# --------------------------------------------------------------------------
# Benzinga (direct)
# --------------------------------------------------------------------------

BENZINGA_NEWS_URL = "https://api.benzinga.com/api/v2/news"
BENZINGA_CHANNELS_URL = "https://api.benzinga.com/api/v2.1/news/channels"
BENZINGA_PAGE_SIZE = 100


def _benzinga_get(url: str, **params: object) -> object:
    # The docs list a header option, but only the token query param works for news.
    params = {"token": os.environ["BENZINGA_API_KEY"], **params}
    return get_json(url, params, headers={"Accept": "application/json"})


def _benzinga_time(value: str | None) -> datetime | None:
    # RFC 2822, e.g. "Fri, 10 Mar 2023 09:41:52 -0400". The -0400 offset is a real
    # offset year-round (checked against publishedSince), so parsing it directly is correct.
    if not value:
        return None
    try:
        return to_utc(parsedate_to_datetime(value))
    except (TypeError, ValueError):
        return None


def benzinga_fetch_window(start_utc: datetime, end_utc: datetime) -> list[dict]:
    """All Benzinga news created in [start_utc, end_utc). Returns raw pages."""
    pages: list[dict] = []
    page = 0
    while True:
        items = _benzinga_get(
            BENZINGA_NEWS_URL,
            publishedSince=int(start_utc.timestamp()),
            sort="created:asc",
            displayOutput="abstract",
            pageSize=BENZINGA_PAGE_SIZE,
            page=page,
        )
        items = items if isinstance(items, list) else []
        pages.append({"page": page, "items": items})
        # The API may cap pageSize below what we ask (seen: 25), so a short page
        # doesn't mean the end. Stop on an empty page or once past the window.
        last = _benzinga_time(items[-1].get("created")) if items else None
        if not items or (last and last >= end_utc):
            return pages
        page += 1


def benzinga_parse(item: dict) -> Article:
    return Article(
        source="benzinga",
        source_id=str(item.get("id", "")),
        headline=clean_text(item.get("title")),
        summary=clean_text(item.get("teaser")),
        url=item.get("url") or "",
        published_at=_benzinga_time(item.get("created")),
        updated_at=_benzinga_time(item.get("updated")),
        channels=tuple(c["name"] for c in item.get("channels") or [] if c.get("name")),
        symbols=tuple(s["name"].upper() for s in item.get("stocks") or [] if s.get("name")),
    )


def benzinga_parse_pages(pages: list[dict]) -> list[Article]:
    return [benzinga_parse(item) for p in pages for item in p["items"]]


def benzinga_fetch_earliest() -> Article | None:
    items = _benzinga_get(BENZINGA_NEWS_URL, sort="created:asc", pageSize=1, displayOutput="headline")
    return benzinga_parse(items[0]) if isinstance(items, list) and items else None


def benzinga_fetch_channels() -> dict:
    return _benzinga_get(BENZINGA_CHANNELS_URL)


# --------------------------------------------------------------------------
# Alpaca
# --------------------------------------------------------------------------

ALPACA_NEWS_URL = "https://data.alpaca.markets/v1beta1/news"
ALPACA_PAGE_SIZE = 50


def _alpaca_get(**params: object) -> dict:
    headers = {
        "APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
        "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"],
        "Accept": "application/json",
    }
    return get_json(ALPACA_NEWS_URL, params, headers=headers)


def _iso_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _alpaca_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return to_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        return None


def alpaca_fetch_window(start_utc: datetime, end_utc: datetime) -> list[dict]:
    """All Alpaca news in [start_utc, end_utc). Returns raw pages."""
    pages: list[dict] = []
    token: str | None = None
    while True:
        params: dict[str, object] = {
            "start": _iso_z(start_utc),
            "end": _iso_z(end_utc),
            "sort": "asc",
            "limit": ALPACA_PAGE_SIZE,
            "include_content": "false",
        }
        if token:
            params["page_token"] = token
        body = _alpaca_get(**params)
        pages.append(body)
        token = body.get("next_page_token")
        if not token:
            return pages


def alpaca_parse(item: dict) -> Article:
    return Article(
        source="alpaca",
        source_id=str(item.get("id", "")),
        headline=clean_text(item.get("headline")),
        summary=clean_text(item.get("summary")),
        url=item.get("url") or "",
        published_at=_alpaca_time(item.get("created_at")),
        updated_at=_alpaca_time(item.get("updated_at")),
        channels=(),
        symbols=tuple(s.upper() for s in item.get("symbols") or []),
    )


def alpaca_parse_pages(pages: list[dict]) -> list[Article]:
    return [alpaca_parse(item) for p in pages for item in p.get("news") or []]


def alpaca_fetch_earliest() -> Article | None:
    body = _alpaca_get(start="2000-01-01T00:00:00Z", sort="asc", limit=1, include_content="false")
    news = body.get("news") or []
    return alpaca_parse(news[0]) if news else None


SOURCES = (
    Source("alpaca", ("ALPACA_API_KEY", "ALPACA_API_SECRET"), alpaca_fetch_window, alpaca_parse_pages, alpaca_fetch_earliest),
    Source("benzinga", ("BENZINGA_API_KEY",), benzinga_fetch_window, benzinga_parse_pages, benzinga_fetch_earliest),
)


# --------------------------------------------------------------------------
# Cache
# --------------------------------------------------------------------------


def cached(path: Path, fetch: Callable[[], object]) -> object:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data


def load_session(source: Source, session: Session) -> list[Article]:
    path = RAW_DIR / source.name / f"{session.day.isoformat()}.json"
    data = cached(
        path,
        lambda: {
            "source": source.name,
            "session_day": session.day.isoformat(),
            "session_start_utc": session.start_utc.isoformat(),
            "session_end_utc": session.end_utc.isoformat(),
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
            "pages": source.fetch_window(session.start_utc, session.end_utc),
        },
    )
    articles = source.parse_pages(data["pages"])
    # Keep the window exact; undated articles are kept so they can be counted.
    seen: set[str] = set()
    out: list[Article] = []
    for a in articles:
        if a.source_id in seen:
            continue
        seen.add(a.source_id)
        if a.published_at is None or session.start_utc <= a.published_at < session.end_utc:
            out.append(a)
    return out


# --------------------------------------------------------------------------
# Labels
# --------------------------------------------------------------------------


def load_noise_filter() -> Callable[[Article], bool] | None:
    """Returns is_noise(article) built on rules.py, or None if rules.py is missing."""
    if not RULES_PATH.exists():
        return None
    spec = importlib.util.spec_from_file_location("news_terminal_rules", RULES_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses need the module registered
    spec.loader.exec_module(module)

    def is_noise(article: Article) -> bool:
        result = module.classify_headline(article.headline, article.summary)
        return result.category == "earnings/noise" or result.noise_score >= NOISE_THRESHOLD

    return is_noise


def macro_reasons(article: Article) -> list[str]:
    reasons: list[str] = []
    channels = sorted(set(article.channels) & MACRO_CHANNELS)
    if channels:
        reasons.append("channel:" + "|".join(channels))
    keywords = {m.group(0).lower() for m in MACRO_KEYWORDS.finditer(f"{article.headline} {article.summary}")}
    if "DOW" in article.symbols:
        keywords.discard("dow")  # Dow Inc. (ticker DOW), not the index
    if keywords:
        reasons.append("keyword:" + "|".join(sorted(keywords)))
    if not article.symbols:
        reasons.append("no-symbols")
    elif set(article.symbols) <= INDEX_ETFS:
        reasons.append("index-etf-only")
    return reasons


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------


@dataclass
class DayStats:
    day: date
    kind: str
    total: int
    after_noise: int
    macro: int
    missing_time: int
    median_update_gap_s: float | None

    @property
    def pct_macro(self) -> float:
        return 100 * self.macro / self.after_noise if self.after_noise else 0.0


def day_stats(day: date, kind: str, articles: list[Article], kept: list[Article], macro: list[Article]) -> DayStats:
    gaps = [
        (a.updated_at - a.published_at).total_seconds()
        for a in articles
        if a.published_at and a.updated_at
    ]
    return DayStats(
        day=day,
        kind=kind,
        total=len(articles),
        after_noise=len(kept),
        macro=len(macro),
        missing_time=sum(1 for a in articles if a.published_at is None),
        median_update_gap_s=statistics.median(gaps) if gaps else None,
    )


def fmt_gap(seconds: float | None) -> str:
    if seconds is None:
        return "-"
    if seconds < 120:
        return f"{seconds:.0f}s"
    if seconds < 7200:
        return f"{seconds / 60:.0f}m"
    return f"{seconds / 3600:.1f}h"


def print_table(source: str, rows: Iterable[DayStats]) -> None:
    header = f"{'day':<11} {'kind':<8} {'total':>6} {'kept':>6} {'macro':>6} {'%macro':>7} {'no_ts':>6} {'upd_gap':>8}"
    print(f"\n=== {source} ===")
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r.day.isoformat():<11} {r.kind:<8} {r.total:>6} {r.after_noise:>6} {r.macro:>6} "
            f"{r.pct_macro:>6.1f}% {r.missing_time:>6} {fmt_gap(r.median_update_gap_s):>8}"
        )


def sample_rows(source: str, day: date, macro: list[Article], non_macro: list[Article]) -> list[dict]:
    rng = random.Random(f"{source}-{day.isoformat()}")
    picks = [("macro", a) for a in rng.sample(macro, min(MACRO_SAMPLE_SIZE, len(macro)))]
    picks += [("non-macro", a) for a in rng.sample(non_macro, min(NON_MACRO_SAMPLE_SIZE, len(non_macro)))]
    return [
        {
            "source": source,
            "session_day": day.isoformat(),
            "label": label,
            "reasons": ";".join(macro_reasons(a)),
            "published_at_utc": a.published_at.isoformat() if a.published_at else "",
            "headline": a.headline,
            "summary": a.summary,
            "channels": "|".join(a.channels),
            "symbols": "|".join(a.symbols),
            "url": a.url,
            "my_label": "",
        }
        for label, a in picks
    ]


def main() -> None:
    load_dotenv(ROOT / ".env")
    is_noise = load_noise_filter()
    if is_noise is None:
        print("rules.py not found; skipping the noise filter.")

    days = [(d, "shock") for d in SHOCK_DAYS] + [(d, "control") for d in CONTROL_DAYS]
    days.sort()
    samples: list[dict] = []
    earliest: dict[str, Article | None] = {}

    for source in SOURCES:
        missing = [v for v in source.env_vars if not os.environ.get(v)]
        if missing:
            print(f"\nSkipping {source.name}: missing {', '.join(missing)}")
            continue

        if source.name == "benzinga":
            cached(RAW_DIR / "benzinga" / "channels.json", benzinga_fetch_channels)

        rows: list[DayStats] = []
        for day, kind in days:
            articles = load_session(source, session_for(day))
            kept = [a for a in articles if not (is_noise and is_noise(a))]
            macro = [a for a in kept if macro_reasons(a)]
            non_macro = [a for a in kept if not macro_reasons(a)]
            rows.append(day_stats(day, kind, articles, kept, macro))
            samples += sample_rows(source.name, day, macro, non_macro)
        print_table(source.name, rows)

        shock = [r.macro for r in rows if r.kind == "shock"]
        control = [r.macro for r in rows if r.kind == "control"]
        print(
            f"median macro/session: shock {statistics.median(shock):.0f}, "
            f"control {statistics.median(control):.0f}"
        )

        raw = cached(
            RAW_DIR / source.name / "earliest.json",
            lambda: _article_to_json(source.fetch_earliest()),
        )
        earliest[source.name] = raw

    if samples:
        out = RAW_DIR / "samples.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(samples[0]))
            writer.writeheader()
            writer.writerows(samples)
        print(f"\nWrote {len(samples)} samples to {out.relative_to(ROOT)}")

    if earliest:
        print("\nEarliest available article:")
        for name, item in earliest.items():
            if item:
                print(f"  {name:<9} {item['published_at']}  {item['headline'][:70]}")
            else:
                print(f"  {name:<9} none returned")


def _article_to_json(article: Article | None) -> dict | None:
    if article is None:
        return None
    return {
        "source_id": article.source_id,
        "headline": article.headline,
        "published_at": article.published_at.isoformat() if article.published_at else None,
    }


if __name__ == "__main__":
    main()
