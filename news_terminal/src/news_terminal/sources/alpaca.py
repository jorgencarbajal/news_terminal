"""
Alpaca news API client.

Talks to https://data.alpaca.markets/v1beta1/news (the full Benzinga feed, 2015 onward).
This module only downloads; it never parses or cleans articles.

Things to know about this API (checked 2026-11-11):
- The `start` / `end` filter and the sort order use `updated_at`, not `created_at`.
  Each article shows up in the window of its latest edit.
- Rate limit is 200 requests/min per account (`X-Ratelimit-*` response headers).
- Max 50 articles per page; more pages come via `next_page_token`.
"""

from __future__ import annotations

import os
import random
import time
from datetime import datetime, timezone

import requests

NEWS_URL = "https://data.alpaca.markets/v1beta1/news"
PAGE_SIZE = 50

# Alpaca allows 200/min. Stay a bit under so retries and other scripts have room.
DEFAULT_MAX_PER_MINUTE = 180

MAX_RETRIES = 6
MAX_BACKOFF_S = 120
TIMEOUT_S = 60


class AlpacaError(RuntimeError):
    """A request kept failing after all retries (network errors, 429s, or 5xx)."""


class AlpacaClient:
    """Sends throttled, retried GET requests to the Alpaca news endpoint."""

    def __init__(self, key_id: str, secret: str, max_per_minute: int = DEFAULT_MAX_PER_MINUTE) -> None:
        # One Session reuses the same connection for every request (faster, fewer handshakes).
        self.session = requests.Session()
        self.session.headers.update(
            {
                "APCA-API-KEY-ID": key_id,
                "APCA-API-SECRET-KEY": secret,
                "Accept": "application/json",
            }
        )
        self.min_interval_s = 60 / max_per_minute
        self._last_request_at = 0.0
        self.request_count = 0

    @classmethod
    def from_env(cls, max_per_minute: int = DEFAULT_MAX_PER_MINUTE) -> AlpacaClient:
        """Builds a client from ALPACA_API_KEY / ALPACA_API_SECRET (load .env before calling)."""
        key_id = os.environ.get("ALPACA_API_KEY")
        secret = os.environ.get("ALPACA_API_SECRET")
        if not key_id or not secret:
            raise SystemExit("Missing ALPACA_API_KEY / ALPACA_API_SECRET (put them in .env at the repo root).")
        return cls(key_id, secret, max_per_minute)

    # ------------------------------------------------------------------
    # Requests
    # ------------------------------------------------------------------

    def _wait_turn(self) -> None:
        """Sleeps just long enough to keep requests evenly spaced under the rate limit."""
        wait = self.min_interval_s - (time.monotonic() - self._last_request_at)
        if wait > 0:
            time.sleep(wait)
        self._last_request_at = time.monotonic()

    def get(self, params: dict[str, object]) -> dict:
        """One GET with retries. Returns the parsed JSON body.

        Retries network errors, 429 (too many requests), and 5xx (server errors).
        Any other 4xx (bad key, bad params) raises requests.HTTPError right away,
        because retrying can't fix it.
        """
        last_problem = ""
        for attempt in range(MAX_RETRIES):
            self._wait_turn()
            try:
                resp = self.session.get(NEWS_URL, params=params, timeout=TIMEOUT_S)
            except (requests.ConnectionError, requests.Timeout) as exc:
                last_problem = f"{type(exc).__name__}: {exc}"
                time.sleep(_backoff(attempt))
                continue

            self.request_count += 1

            if resp.status_code == 429:
                last_problem = "429 Too Many Requests"
                time.sleep(_seconds_until_reset(resp) or _backoff(attempt))
                continue
            if resp.status_code >= 500:
                last_problem = f"{resp.status_code} server error"
                time.sleep(_backoff(attempt))
                continue

            resp.raise_for_status()  # other 4xx: stop now
            _pause_if_quota_empty(resp)
            return resp.json()

        raise AlpacaError(f"gave up after {MAX_RETRIES} attempts ({last_problem}); params={params}")

    # ------------------------------------------------------------------
    # News
    # ------------------------------------------------------------------

    def fetch_window(self, start_utc: datetime, end_utc: datetime) -> list[dict]:
        """Every page of news whose updated_at falls in the window. Returns raw page bodies."""
        base = window_params(start_utc, end_utc)
        pages: list[dict] = []
        seen_tokens: set[str] = set()
        token: str | None = None
        while True:
            params = {**base, "page_token": token} if token else base
            body = self.get(params)
            pages.append(body)
            token = body.get("next_page_token")
            if not token:
                return pages
            if token in seen_tokens:  # the API should never do this, but don't loop forever
                raise AlpacaError(f"repeated next_page_token {token!r} for window {base['start']}..{base['end']}")
            seen_tokens.add(token)


def window_params(start_utc: datetime, end_utc: datetime) -> dict[str, object]:
    """Query params for one window (saved into each raw file so a pull can be reproduced)."""
    return {
        "start": iso_z(start_utc),
        "end": iso_z(end_utc),
        "sort": "asc",
        "limit": PAGE_SIZE,
        "include_content": "false",  # never download full article bodies
    }


def iso_z(value: datetime) -> str:
    """2020-03-16T00:00:00Z format, which Alpaca expects."""
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _backoff(attempt: int) -> float:
    """Exponential backoff with jitter: about 2s, 4s, 8s, ... capped at MAX_BACKOFF_S.

    The jitter only stops retries from lining up with each other; it isn't for hiding anything.
    """
    return min(MAX_BACKOFF_S, 2 ** (attempt + 1)) * random.uniform(0.75, 1.25)


def _seconds_until_reset(resp: requests.Response) -> float | None:
    """How long until the rate-limit window resets, from Retry-After or X-Ratelimit-Reset."""
    retry_after = resp.headers.get("Retry-After")
    if retry_after and retry_after.isdigit():
        return float(retry_after) + 1
    reset = resp.headers.get("X-Ratelimit-Reset")  # unix seconds
    if reset and reset.isdigit():
        return min(MAX_BACKOFF_S, max(1.0, int(reset) - time.time() + 1))
    return None


def _pause_if_quota_empty(resp: requests.Response) -> None:
    """If the minute's quota is used up (e.g., another script shares the key), wait for the reset."""
    remaining = resp.headers.get("X-Ratelimit-Remaining")
    if remaining is not None and remaining.isdigit() and int(remaining) <= 1:
        time.sleep(_seconds_until_reset(resp) or 60)
