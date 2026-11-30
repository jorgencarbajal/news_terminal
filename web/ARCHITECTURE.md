# markets.jorgecarbajal.dev: how the site fits together

Two pages: a 2015–2026 timeline (home) and a deep dive for each of 8 events. One FastAPI process serves both the JSON API and the built React site; the data lives in MySQL on Kepler. No headline text is stored or shown anywhere (it's licensed): only aggregates, stats, and topic keywords.

## How data gets to the page

```
data/derived/*.parquet, results/*.csv, data/raw/fred/VIXCLS.csv   (laptop, not in git)
        │  uv run python scripts/export_site_seed.py               (root project: pandas, scipy)
        ▼
web/seed/*.csv  +  web/events.toml                                 (in git: aggregates only)
        │  uv run python -m markets_api.load_seed                  (web project: csv + SQLAlchemy)
        ▼
MySQL `news_terminal` on Kepler                                    (schema: markets_api/schema.sql)
        │  SQL in markets_api/queries.py
        ▼
FastAPI  /api/*  (markets_api/main.py)  ── JSON ──►  React app (web/frontend)  ──►  ECharts
```

- `scripts/export_site_seed.py` recomputes the event-window r values exactly like `scripts/plot_event_vix.py` and refuses to write if they don't match the class figures, or if any headline column would be exported.
- `web/events.toml` is the one place to edit event names, windows, hover lines, and summaries. Edit it, rerun the export, then rerun `load_seed`.

## Folder map

```
web/
  pyproject.toml, uv.lock      backend dependencies (its own uv project: no torch etc. on the server)
  .env                         MySQL settings (git-ignored; copy .env.example)
  events.toml                  the 8 events: metadata + drafted summaries
  seed/                        CSVs loaded into MySQL
  markets_api/
    db.py                      SQLAlchemy engine from .env
    schema.sql                 CREATE TABLEs, with comments
    load_seed.py               create tables + load seed/ (rerunnable; --reset drops first)
    queries.py                 every SQL statement (window functions for the moving averages)
    main.py                    the /api routes + serves frontend/dist (SPA fallback)
  frontend/                    Vite + React + TypeScript
    src/main.tsx               entry: fonts, theme, React Query, routes
    src/api.ts                 response types + one hook per endpoint
    src/theme.css              all styling (CSS variables at the top)
    src/lib/                   theme colors for charts, formatting, ECharts setup
    src/charts/indexVix.ts     index-on-top / VIX-below chart (home timeline + event page)
    src/charts/topicBubbles.ts the topic bubble chart (event page)
    src/components/            Panel, TopBar, Gauge, DayPanel, EventsList, ResultTable, EChart wrapper…
    src/pages/                 Layout (frame), Home, EventPage
  deploy/                      systemd unit, cloudflared rule, DEPLOY.md
```

## The database

| Table | One row per | Used by |
|---|---|---|
| `index_daily` | session × variant (`all`/`core`) | timeline, day panel, event charts |
| `vix_daily` | trading day | same |
| `events` | event | event list, event pages |
| `event_stats` | event × variant (window r, p, n) | event list, summary box |
| `event_topics` | event × top-5 topic | bubble chart rows |
| `event_topic_weeks` | event × topic × week | bubbles |
| `vix_tests` | full-sample test (variant, lag, method…) | home result table |
| `meta` | key/value (data_through, versions) | top bar |

Worth reading in `queries.py`: `SERIES` computes the 5- and 21-session moving averages with `AVG(...) OVER (... ROWS BETWEEN n PRECEDING AND CURRENT ROW)` over the full table *before* filtering dates, so the first days of a window still average over full frames; `EVENT_LIST` pivots the two variants' r into columns with `MAX(CASE ...)`.

## API

All GET, JSON, cached 5 min by browsers. Interactive docs at `/api/docs` while the server runs.

| Route | Returns |
|---|---|
| `/api/health` | `{"ok": true}` after a `SELECT 1` |
| `/api/meta` | data_through, first/latest session, versions |
| `/api/timeline` | every session: dates, all/core (daily, 5-session, 21-session avg), vix |
| `/api/day/{date}` | one session (or the closest earlier): index, z, headline counts, VIX |
| `/api/events` | the 8 events with hover text, VIX peak, r(all), r(core) |
| `/api/events/{slug}` | everything for one event page |
| `/api/results` | full-sample same-day Pearson r, p, n for all/core |

## Local development (Windows laptop)

1. Open the tunnel to Kepler's MySQL and leave the window open:
   `ssh -L 3307:localhost:3306 jorgencarbajal@kepler` (`web/.env` uses `MYSQL_PORT=3307`)
2. Backend, from `web/`: `uv sync`, then `uv run uvicorn markets_api.main:app --port 8010 --reload`
3. Frontend, from `web/frontend/`: `npm install`, then `npm run dev` → http://localhost:5173 (it forwards `/api` to :8010)

Or skip step 3: `npm run build` once, and http://localhost:8010 serves the built site straight from FastAPI.

Lag in dev is mostly the SSH tunnel (each day-panel lookup is a round trip to Kepler); on Kepler, MySQL is local.

## Where to change things

| Change | Where |
|---|---|
| Colors / glow / radius / font | `frontend/src/theme.css` (and `src/lib/theme.ts` for chart colors) |
| Event text or windows | `web/events.toml` → export → load_seed |
| Timeline smoothing | `queries.py` (`w21` window) + `charts/indexVix.ts` (`avgKey`) |
| Bubble sizes / tone scale | `charts/topicBubbles.ts` (`MAX_BUBBLE`), `lib/theme.ts` (`TONE_LIMIT`) |
| A new API field | `queries.py` → `main.py` → `api.ts` type → component |

## Later: a live daily version

A systemd timer on Kepler that runs once after the close:
1. fetch the day's Alpaca news + the FRED VIX close (the backfill code in `src/news_terminal/` already does the fetching),
2. clean, tag, and FinBERT-score the new headlines (CPU is fine for one day's ~1–3k headlines),
3. compute the session's score, z against the previous 126 sessions, and index for both variants,
4. `INSERT ... ON DUPLICATE KEY UPDATE` one row per variant into `index_daily` and one row into `vix_daily`.

The API and frontend need no changes: the timeline reads whatever is in the tables, and the top bar's "DATA THRU" comes from the latest session. (Update `meta.data_through` too, or drop it in favor of `MAX(session_date)`, which `/api/meta` already returns as `latest_session`.)
