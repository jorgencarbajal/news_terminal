"""FastAPI app: read-only JSON API under /api, plus the built React site at /.

Run from web/:
    uv run uvicorn markets_api.main:app --port 8010 --reload        (laptop, dev)
    uv run uvicorn markets_api.main:app --host 127.0.0.1 --port 8010 (Kepler, via systemd)

Series come back "columnar" (one array per field, same length) instead of a list
of row objects: smaller JSON and the shape ECharts wants.
"""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import Connection

from markets_api import queries as q
from markets_api.db import WEB_DIR, engine

DIST_DIR = (WEB_DIR / "frontend" / "dist").resolve()
FAR_PAST, FAR_FUTURE = date(1900, 1, 1), date(2100, 1, 1)

app = FastAPI(title="markets.jorgecarbajal.dev", docs_url="/api/docs", openapi_url="/api/openapi.json")
api = APIRouter(prefix="/api")


@app.middleware("http")
async def cache_api_responses(request: Request, call_next):
    """The data only changes when the seed is reloaded, so let browsers cache for 5 minutes."""
    response = await call_next(request)
    if request.url.path.startswith("/api/") and response.status_code == 200:
        response.headers["Cache-Control"] = "public, max-age=300"
    return response


# --- helpers -------------------------------------------------------------------------
def num(value) -> float | None:
    """DECIMAL -> float, NULL stays None, rounded so the JSON stays small."""
    if value is None:
        return None
    return round(float(value), 4)


def iso(value: date | None) -> str | None:
    return value.isoformat() if value else None


def plain(row) -> dict:
    """A result row -> JSON-friendly dict (dates as ISO strings, Decimals as floats)."""
    out = {}
    for key, value in row._mapping.items():
        if isinstance(value, date):
            out[key] = value.isoformat()
        elif isinstance(value, (Decimal, float)):
            out[key] = num(value)
        else:
            out[key] = value
    return out


FIELDS = ("index", "smooth", "smooth_long")  # daily, 5-session avg, 21-session avg


def series(conn: Connection, start: date, end: date) -> dict:
    """Index (daily + 5- and 21-session avgs) for both variants and VIX, one entry per session.

    The SQL returns one row per (session, variant); this folds the two variants
    into columns so every array lines up with `dates`.
    """
    out = {"dates": [], "vix": [], "all": {f: [] for f in FIELDS}, "core": {f: [] for f in FIELDS}}
    for row in conn.execute(q.SERIES, {"start": start, "end": end}):
        day = row.session_date.isoformat()
        if not out["dates"] or out["dates"][-1] != day:  # first row of a new session
            out["dates"].append(day)
            out["vix"].append(num(row.vix_close))
            for variant in ("all", "core"):  # placeholders, filled below
                for f in FIELDS:
                    out[variant][f].append(None)
        out[row.variant]["index"][-1] = num(row.index_0_100)
        out[row.variant]["smooth"][-1] = num(row.smooth)
        out[row.variant]["smooth_long"][-1] = num(row.smooth_long)
    return out


# --- routes ----------------------------------------------------------------------------
@api.get("/health")
def health():
    with engine.connect() as conn:
        conn.execute(q.HEALTH)
    return {"ok": True}


@api.get("/meta")
def meta():
    with engine.connect() as conn:
        out = {row.k: row.v for row in conn.execute(q.META)}
        out["first_session"] = iso(conn.execute(q.FIRST_SESSION).scalar())
        out["latest_session"] = iso(conn.execute(q.LATEST_SESSION).scalar())
    return out


@api.get("/timeline")
def timeline():
    """Every session from the first index value to the last."""
    with engine.connect() as conn:
        return series(conn, FAR_PAST, FAR_FUTURE)


@api.get("/day/{day}")
def day_detail(day: date):
    """One session (or the closest earlier one): index, z, headline count per variant, and VIX."""
    with engine.connect() as conn:
        session = conn.execute(q.NEAREST_SESSION, {"day": day}).scalar()
        if session is None:
            raise HTTPException(404, f"no index value on or before {day}")
        rows = conn.execute(q.DAY, {"day": session}).all()
    out = {"session_date": session.isoformat(), "vix": num(rows[0].vix_close)}
    for row in rows:
        out[row.variant] = {"index_0_100": num(row.index_0_100), "z": num(row.z), "n_articles": row.n_articles}
    return out


@api.get("/events")
def event_list():
    with engine.connect() as conn:
        return [plain(row) for row in conn.execute(q.EVENT_LIST)]


@api.get("/events/{slug}")
def event_detail(slug: str):
    """Everything the event page needs, in one request."""
    with engine.connect() as conn:
        event = conn.execute(q.EVENT, {"slug": slug}).first()
        if event is None:
            raise HTTPException(404, f"unknown event: {slug}")
        neighbors = conn.execute(q.EVENT_NEIGHBORS, {"order": event.sort_order}).first()
        stats = {row.variant: {"r": num(row.r), "p": row.p, "n": row.n}
                 for row in conn.execute(q.EVENT_STATS, {"slug": slug})}
        topics = [plain(row) for row in conn.execute(q.EVENT_TOPICS, {"slug": slug})]
        weeks = [plain(row) for row in conn.execute(q.EVENT_TOPIC_WEEKS, {"slug": slug})]
        chart = series(conn, event.chart_start, event.chart_end)
        topic_window = series(conn, event.topic_start, event.topic_end)

    return {
        "event": plain(event),
        "prev_slug": neighbors.prev_slug,
        "next_slug": neighbors.next_slug,
        "stats": stats,
        "chart": chart,
        "topics": topics,
        "weeks": weeks,
        # core 5-session average under the bubble chart
        "topic_index": {"dates": topic_window["dates"], "smooth": topic_window["core"]["smooth"]},
    }


@api.get("/results")
def results():
    """Full-sample, same-day Pearson r: daily change in index z vs. daily change in VIX."""
    with engine.connect() as conn:
        return [{"variant": row.variant, "r": num(row.r), "p": row.p, "n": row.n}
                for row in conn.execute(q.RESULTS)]


app.include_router(api)


# --- the React site ------------------------------------------------------------------
# Registered last, so /api routes win. Any path that is a real file in dist/
# (JS, CSS, fonts) is served as-is; anything else gets index.html and React
# Router picks the page. That's what makes a hard refresh on /event/svb work.
@app.get("/{path:path}", include_in_schema=False)
def site(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "unknown API route")
    file = (DIST_DIR / path).resolve()
    if path and file.is_file() and DIST_DIR in file.parents:  # parents check blocks ../ tricks
        return FileResponse(file)
    index = DIST_DIR / "index.html"
    if index.is_file():
        return FileResponse(index)
    raise HTTPException(404, "frontend not built yet: run `npm run build` in web/frontend")
