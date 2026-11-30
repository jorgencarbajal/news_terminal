# Build prompt: markets.jorgecarbajal.dev

Paste everything below the line into a new Claude Code session at the repo root (`C:\dev\news_terminal`).

---

Build the project website for this repo, start to finish. All decisions are already made (below). Don't re-plan; build. There are two required pause points (marked **PAUSE**); stop there and wait for me.

**Exception to CLAUDE.md:** CLAUDE.md says I write code line by line. That rule does **not** apply to this task. Write all the files yourself. Do not edit existing files in `src/`, `scripts/`, `notebooks/`, `README.md`, or `CLAUDE.md` (except adding `/web/frontend/node_modules/` etc. to `.gitignore`). Comment the code well enough that I can read it later to learn the layout, and finish with a short `web/ARCHITECTURE.md`.

## 1. What the site is

A daily **news fear/greed index** (0–100) built from ~2.3M Benzinga headlines (2015-01-05 → 2026-11-11), scored with FinBERT (article score = p_pos − p_neg), averaged per market session, z-scored against the past 126 sessions, mapped to 0–100 with the normal CDF (50 = normal, low = fear, high = greed). Two variants: `all` and `core` (drops templates, halts, analyst ratings, earnings). Tested against VIX: same-day daily changes correlate at r ≈ −0.11 (very significant); lags 1–5 ≈ 0.

- **Audience:** CS majors in a database class. So the real MySQL backend, a clean schema, and readable SQL are a feature.
- **Feel:** Bloomberg terminal. Black background, amber/yellow text, IBM Plex Mono, **rounded panels** with a soft amber glow, smooth hover/zoom. Simple and interactive.
- **No headlines anywhere on the site.** They are licensed. Only aggregates, topic keywords, and stats.
- Two pages: **Home** (timeline) and **Event** (one deep-dive per event, 8 events).

## 2. Repo layout to create

```
web/
  pyproject.toml            # its OWN uv project (fastapi, uvicorn, sqlalchemy, pymysql, python-dotenv); requires-python >=3.12
  .env.example              # MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DB
  events.toml               # the 8 events: hand-editable metadata + summaries (single source of truth for the site)
  seed/                     # CSVs written by scripts/export_site_seed.py; committed to git (aggregates only)
  markets_api/
    __init__.py
    db.py                   # SQLAlchemy engine from env vars (use URL.create so passwords with ! etc. work)
    schema.sql              # CREATE TABLE statements (readable, commented; this is shown to a DB class)
    load_seed.py            # python -m markets_api.load_seed : create tables, truncate, load web/seed/*.csv + events.toml. Rerunnable.
    queries.py              # all SQL in one place, as text() with named params
    main.py                 # FastAPI app: /api/* routes + serves web/frontend/dist with SPA fallback
  frontend/                 # Vite + React + TypeScript
    ...
  deploy/
    markets-api.service     # systemd unit
    cloudflared-ingress.yml # the snippet to add to /etc/cloudflared/config.yml
    DEPLOY.md               # step-by-step deploy on Kepler
  ARCHITECTURE.md
scripts/
  export_site_seed.py       # runs in the ROOT uv project (has pandas/scipy); reads parquet/CSV, writes web/seed/*.csv
```

The root project pins Python <3.13 and pulls torch/bertopic, so the web backend must be its own uv project under `web/` (Kepler only installs `web/`).

## 3. Inputs (already on disk; read-only)

| File | Contents |
|---|---|
| `data/derived/daily_index__v2.parquet` | `session_date`, `variant` (`all`/`core`), `n_articles`, `score`, `z`, `index_0_100`. 2015-01-05 → 2026-11-11. `z`/`index_0_100` are NaN for the first 126 sessions. |
| `data/raw/fred/VIXCLS.csv` | `observation_date`, `VIXCLS` (blank on holidays; drop them). Public FRED data. Runs past 2026-11-11; keep only dates ≤ the last index session. |
| `results/vix_tests__v1.csv` | `variant, drop_late, lag, method, drop_extreme, n, r, p` |
| `data/derived/topics/event_topics__<slug>__v2.parquet` | one row per topic: `topic, name, size, keywords, mean_score, examples, pull, top_rank` (`top_rank` 1–5 for the top 5, else null). **`examples` and `name` contain headline text: never export them.** |
| `data/derived/topics/event_topics_weekly__<slug>__v2.parquet` | one row per (week, top-5 topic): `week` (Friday week-end date), `topic, top_rank, keywords, n, share` (share of that week's core headlines, 0–1), `mean_score` (that topic's tone that week, NaN when n = 0) |

Reference scripts that define the methods (match them exactly): `scripts/plot_event_vix.py` (event index/VIX chart + window r), `scripts/event_topics.py` (topics, windows), `scripts/vix_tests.py` (full-sample test).

## 4. The 8 events

Use exactly these (topic windows must match `scripts/event_topics.py`; chart windows are the index/VIX windows):

| slug | name | event_day | chart window (index/VIX) | topic window |
|---|---|---|---|---|
| china2015 | China devaluation crash | 2015-08-24 | 2015-07-13 → 2015-10-09 | 2015-07-13 → 2015-09-04 |
| dec2018 | December 2018 selloff | 2018-12-24 | 2018-11-12 → 2019-02-08 | 2018-11-01 → 2019-01-04 |
| covid | COVID crash | 2020-03-16 | 2020-02-01 → 2020-04-30 | 2020-01-21 → 2020-03-20 |
| gamestop | GameStop squeeze | 2021-01-27 | 2020-12-14 → 2021-03-12 | 2020-12-07 → 2021-02-05 |
| ukraine | Russia invades Ukraine | 2022-02-24 | 2022-01-10 → 2022-04-08 | 2022-01-03 → 2022-03-11 |
| svb | SVB collapse | 2023-03-10 | 2023-02-15 → 2023-04-15 | 2023-02-01 → 2023-03-24 |
| yen2024 | Yen carry-trade unwind | 2024-08-05 | 2024-06-24 → 2024-09-20 | 2024-06-10 → 2024-08-16 |
| tariffs | April 2025 tariffs | 2025-04-03 | 2025-03-15 → 2025-05-15 | 2025-02-10 → 2025-04-11 |

COVID, SVB, and tariffs are the 3 events from my class presentation; the other 5 are among the largest VIX spikes, picked by spike size + clear news story (not by r). Say that on the site in one line.

`web/events.toml`: one `[[event]]` table per row above with `slug, name, event_day, chart_start, chart_end, topic_start, topic_end, hover` (one line, ≤ 90 chars) and `summary` (3–4 sentences). **Draft `hover` and `summary` yourself**: what happened and why markets were scared, then one sentence on what the index did and how it lined up with VIX (use the r values below honestly: tariffs and GameStop are weak, say so). When the top topics include routine ones (executive appointments: "officer, cfo, chief"; economic data releases: "prior, vs, est"), the summary may note they're routine. Mark the file header: `# summaries drafted by Claude, edited by Jorge`.

## 5. `scripts/export_site_seed.py` (root project)

Reads the inputs + `web/events.toml` (stdlib `tomllib`), writes these CSVs to `web/seed/` (UTF-8, header row, ISO dates, empty string for null):

1. `index_daily.csv`: `session_date, variant, n_articles, score, z, index_0_100` (all rows, including the NaN warm-up).
2. `vix_daily.csv`: `obs_date, vix_close` (non-blank, ≤ last index session).
3. `event_stats.csv`: `slug, variant, r, p, n` for each event × variant, computed **exactly like `plot_event_vix.py`**: pivot `z` wide by variant; VIX restricted to index sessions; inner-join; `.diff()` on the **full** series; then slice the chart window; `scipy.stats.pearsonr` on the non-null pairs. Also add `vix_peak, vix_peak_date` per event (max VIX close inside the chart window) to `events.csv`.
4. `events.csv`: everything from `events.toml` + `vix_peak, vix_peak_date, sort_order` (by date).
5. `event_topics.csv`: `slug, topic_id, top_rank, keywords, size, mean_score, pull`, top 5 per event only.
6. `event_topic_weeks.csv`: `slug, topic_id, week_end, n, share, mean_score`.
7. `vix_tests.csv`: the full `results/vix_tests__v1.csv`.
8. `meta.csv`: `key, value`: `data_through` (last session), `index_version=daily_index__v2`, `topics_version=v2`, `exported_at`.

Guards (fail loudly): assert no column named `examples`, `name` (topic name), or `headline` is written; assert every weekly `week_end` falls inside its event's topic window (+ up to 6 days for the Friday end); assert these values reproduce, rounded to 2 decimals (they're from my presentation and from a check run):

| slug | r(all) | r(core) | n |
|---|---|---|---|
| china2015 | −0.25 | −0.21 | 64 |
| dec2018 | −0.39 | −0.29 | 60 |
| covid | −0.45 | −0.44 | 62 |
| gamestop | −0.02 | −0.18 | 61 |
| ukraine | −0.13 | −0.07 | 63 |
| svb | −0.43 | −0.31 | 41 |
| yen2024 | −0.15 | −0.29 | 63 |
| tariffs | −0.05 | −0.08 | 43 |

Print a short summary (row counts per file, the table above). Run it with `uv run python scripts/export_site_seed.py`.

**PAUSE 1:** after the export runs and `events.toml` has drafted summaries, stop. Show me the 8 hover lines + summaries and the seed file sizes, and ask me to review the summaries and **commit `web/seed/` + `web/events.toml` myself**. Don't commit anything.

## 6. MySQL schema (`web/markets_api/schema.sql`)

MySQL 8.4, InnoDB, utf8mb4. Comment every table. Use `DOUBLE` for stats, `DECIMAL(6,2)` for VIX, `DATE` for dates.

```
index_daily(session_date DATE, variant ENUM('all','core'), n_articles INT, score DOUBLE,
            z DOUBLE NULL, index_0_100 DOUBLE NULL, PRIMARY KEY(session_date, variant))
vix_daily(obs_date DATE PRIMARY KEY, vix_close DECIMAL(6,2) NOT NULL)
events(slug VARCHAR(32) PRIMARY KEY, name, event_day, chart_start, chart_end, topic_start, topic_end,
       hover VARCHAR(160), summary TEXT, vix_peak DECIMAL(6,2), vix_peak_date DATE, sort_order INT)
event_stats(slug FK→events, variant ENUM, r, p, n, PRIMARY KEY(slug, variant))
event_topics(slug FK→events, topic_id INT, top_rank TINYINT, keywords VARCHAR(200), size INT,
             mean_score DOUBLE, pull DOUBLE, PRIMARY KEY(slug, topic_id))
event_topic_weeks(slug, topic_id, week_end DATE, n INT, share DOUBLE, mean_score DOUBLE NULL,
                  PRIMARY KEY(slug, topic_id, week_end), FK (slug, topic_id)→event_topics)
vix_tests(variant VARCHAR(20), drop_late BOOL, lag TINYINT, method VARCHAR(10), drop_extreme BOOL,
          n INT, r DOUBLE, p DOUBLE, PRIMARY KEY(variant, drop_late, lag, method, drop_extreme))
meta(k VARCHAR(40) PRIMARY KEY, v VARCHAR(200))
```

`index_daily` and `vix_daily` are designed for a later daily job to `INSERT ... ON DUPLICATE KEY UPDATE` one new session per day. Mention that in a schema comment.

`load_seed.py`: reads `web/seed/*.csv` with the stdlib `csv` module (no pandas on the server), runs `schema.sql` (`CREATE TABLE IF NOT EXISTS`), deletes rows child-tables-first, bulk inserts in one transaction, prints row counts. Empty string → NULL.

## 7. API (`web/markets_api/main.py`, FastAPI)

All GET, JSON, read-only. Return columnar arrays for series (smaller, ECharts-friendly). Set `Cache-Control: public, max-age=300`. Put the SQL in `queries.py` and keep it readable. Use MySQL 8 window functions where they fit; the DB class will read them.

- `GET /api/health` → `{"ok": true}` (runs `SELECT 1`).
- `GET /api/meta` → `data_through`, first non-null session, versions.
- `GET /api/timeline` → `{dates, all: {index, smooth}, core: {index, smooth}, vix}` for every session with non-null `index_0_100`. `smooth` = 5-session trailing average **computed over the full series before filtering** (`AVG(index_0_100) OVER (PARTITION BY variant ORDER BY session_date ROWS BETWEEN 4 PRECEDING AND CURRENT ROW)`), and null unless all 5 values in the frame are non-null (use a `COUNT(...) OVER` with the same frame). `vix` = that date's close or null (LEFT JOIN).
- `GET /api/day/{date}` → for that session (or the nearest earlier session if it isn't one): `session_date`, per variant `{index_0_100, z, n_articles}`, `vix`.
- `GET /api/events` → list: `slug, name, event_day, hover, vix_peak, vix_peak_date, r_all, r_core`, plus the `core` index value on `event_day` (for marker y-position).
- `GET /api/events/{slug}` → `event` (all columns), `stats` (per variant r, p, n), `chart` (sessions in chart window: dates, all/core index + smooth, vix), `topics` (top 5 in rank order: topic_id, rank, keywords, size, mean_score), `weeks` (week_end, topic_id, n, share, mean_score), `topic_index` (core smooth over the topic window). 404 on unknown slug.
- `GET /api/results` → same-day Pearson rows: `method='pearson' AND lag=0 AND drop_late=0 AND drop_extreme=0 AND variant IN ('all','core')` → `variant, r, p, n`. (Expected: all r=−0.115, core r=−0.112, n=2855.)

Serve `web/frontend/dist` at `/` with an SPA fallback: any non-`/api` path that isn't a file returns `index.html` (so `/event/covid` works on refresh). Run with `uvicorn markets_api.main:app --host 127.0.0.1 --port 8010`.

## 8. Frontend (`web/frontend`)

**Stack:** Vite + React + TypeScript (current stable versions; Kepler has Node 22.22), `react-router` (`/` and `/event/:slug`), `@tanstack/react-query` for fetching, `echarts` (direct, through one small `<EChart option={...}/>` wrapper component with resize handling; no wrapper library), `@fontsource/ibm-plex-mono` (self-hosted font). Plain CSS with CSS variables in one `theme.css`; no UI kit. Dev server proxies `/api` → `http://localhost:8010`.

**Theme tokens:**
- background `#000000`; panel `#0a0a0a`; panel border `#2a2a2a`; panel radius `16px`; panel glow `0 0 0 1px #2a2a2a, 0 0 24px rgba(251,139,30,0.08)`, stronger on hover.
- text `#e8e8e8`; muted `#8a8a8a`; amber `#FB8B1E` (headers, `all` series); yellow `#FFD60A` (event markers, highlights); cyan `#4FC3F7` (`core` series); white `#e8e8e8` (VIX); fear red `#FF3B30`; greed green `#30D158`; gridlines `#1c1c1c`.
- Font: IBM Plex Mono everywhere, uppercase panel titles with letter-spacing, tabular numbers.
- Motion: 150–250 ms ease on hover/glow; ECharts animations on. Respect `prefers-reduced-motion`. Dark only (no light theme).
- Smooth zoom: ECharts `dataZoom` (inside + slider) styled amber.
- Responsive: panels stack on narrow screens; usable at 390 px wide with no horizontal scroll.

### Home (`/`)

```
┌ NEWS FEAR/GREED <GO>          IDX 38.2 ▼   VIX 17.4   DATA THRU 2026-11-11 ┐
├────────────────────────────────────────────────────────────────────────────┤
│  INDEX (0–100)                                ◉ ◉        ◉     ◉   ◉        │
│  ~~~~~~~~/\~~~~~~~~\/~~~~~~~~~~/\~~~~~~~~~~~~~\/~~~~~~~~~~~/\~~~~~~~~~      │
│  VIX                                                                       │
│  ____/\_______________________/\\________________/\______/\_______        │
│  [====zoom / range slider 2015 ─────────────────────────── 2026====]       │
├──────────────────────────────┬─────────────────────────────────────────────┤
│ EVENTS (click = deep dive)   │  DAY PANEL (hovered / clicked date)         │
│ 2020-03-16 COVID   r -0.45   │   gauge 0–100 · n headlines · VIX that day  │
│ ...                          │                                             │
├──────────────────────────────┴─────────────────────────────────────────────┤
│ RESULT: same-day table (variant | r | p | n) + one line of method          │
└────────────────────────────────────────────────────────────────────────────┘
```

- **Top bar:** title, latest `core` index value with ▲/▼ vs. previous session, latest VIX, "DATA THRU".
- **Timeline:** one ECharts instance, two stacked grids sharing the x-axis (same style as my `figures/event_vix__v1.png`): top = index 0–100, `all` (amber) and `core` (cyan), each as a faint daily line (opacity ~0.2) + bold 5-session average; dashed horizontal line at 50. Bottom = VIX close (white). Axis pointer linked across both grids. Data from 2015-07 (first non-null) to `data_through`.
- **Event markers:** 8 yellow glowing bubbles on the index grid at (`event_day`, core index that day). Hover → tooltip card: name, date, `hover` line, VIX peak, r(all)/r(core). Click → `/event/:slug`. Also faint yellow vertical bands over each chart window.
- **Hover anywhere else:** tooltip with date, all/core index, VIX, and updates the Day panel. Click pins the Day panel to that date.
- **Events list:** 8 rows (date, name, r(all), r(core)), terminal table style, hover highlights the marker, click navigates.
- **Day panel:** semicircle gauge 0–100 (red → muted → green; fear/greed labels), core value big, all value small, z, n_articles, VIX. Default = latest session.
- **Result table:** `variant | r | p | n` for same-day Pearson (from `/api/results`), plus: "Daily change in the index z-score vs. daily change in VIX close, same session. r is small but very significant; it doesn't lead VIX (lags 1–5 ≈ 0)." Then one line: "Events: my 3 presentation events + 5 of the largest VIX spikes, picked by spike size and news story, not by r." Then a 3-line "how it's built" blurb (FinBERT → session average → 126-session z → 0–100; core vs. all).

### Event page (`/event/:slug`)

```
┌ <BACK   COVID CRASH   event day 2020-03-16 ────────────────────────────────┐
│ INDEX vs VIX                                       │ SUMMARY               │
│  index 0–100: all + core, faint daily +            │ 3–4 lines             │
│  bold 5-session avg, 50 line, dashed event day     │ r(all)  -0.45 (p, n)  │
│  ──────────────────────────────────────            │ r(core) -0.44 (p, n)  │
│  VIX close, same x-axis                            │ VIX peak · date       │
├────────────────────────────────────────────────────┴───────────────────────┤
│ WHAT THE NEWS WAS ABOUT                                                    │
│  bubble chart: rows = 5 topics, x = weeks, bubble size = weekly share,     │
│  color = topic tone that week; dashed event-day line                       │
│  ──────────────────────────────────────                                    │
│  core index, 5-session avg, same x-axis                                    │
└────────────────────────────────────────────────────────────────────────────┘
```

- **Index vs VIX panel:** same chart style as the home timeline, but for the chart window, with a dashed yellow vertical line at `event_day`. Subtitle: `r(all) = −0.45, r(core) = −0.44 (daily changes)`. Mirrors `figures/event_vix__v1.png`.
- **Summary panel (right on desktop, below on mobile):** name, dates, `summary`, a small stats table (variant | r | p | n), VIX peak + date. A muted footnote: "r on daily changes within this window; crisis windows are short and volatile, so r is larger than the full-sample −0.11." And: "Summary drafted with AI."
- **Topic bubble chart:** replaces the line chart in `figures/event_topics__v2.png`, same data. ECharts scatter on a **time** x-axis (week_end dates, so the event-day line lands exactly) and a category y-axis with the 5 topics in rank order (label = keywords, truncated with full text in tooltip). Symbol **area** ∝ share (size = sqrt-scaled, max ~40 px). n = 0 → no bubble. Color = that week's `mean_score` on a diverging scale red `#FF3B30` (−0.6 or lower) → muted grey (0) → green `#30D158` (+0.6 or higher). Soft glow on bubbles, grow on hover. Tooltip: keywords, week ending, share %, n headlines, tone. Dashed yellow line at `event_day`. Under it, sharing the x-axis: core index 5-session avg (cyan) for the topic window, 50 line, event-day line. Caption: "The 5 topics that pulled the index down most in the week before the event. Topics are fit on the whole window, so they use hindsight: this explains, it doesn't predict."
- Prev / next event links at the bottom.

Loading states: a blinking block cursor `▌`. Error state: a red terminal line `ERR: ...`.

**PAUSE 2:** after the theme + Home page work against the real API (data from the laptop via the SSH tunnel; see §9), stop. Give me the URL to open (`npm run dev`) and ask me about layout and theme before building the Event page.

## 9. Local dev (Windows laptop)

- MySQL lives only on Kepler. For dev, I open an SSH tunnel: `ssh -L 3307:localhost:3306 jorgencarbajal@kepler`, and `web/.env` uses `MYSQL_HOST=127.0.0.1`, `MYSQL_PORT=3307`, `MYSQL_USER=news`, `MYSQL_DB=news_terminal`. I'll fill in the password myself; never print or log it.
- Backend: `cd web; uv sync; uv run python -m markets_api.load_seed; uv run uvicorn markets_api.main:app --port 8010 --reload`.
- Frontend: `cd web/frontend; npm install; npm run dev`.
- Write these in `web/ARCHITECTURE.md` too. If the tunnel isn't open when you need the DB, ask me to open it; don't work around it.

## 10. Deploy (Kepler) — write the files and `web/deploy/DEPLOY.md`; don't run anything on Kepler

Kepler: Ubuntu 26.04, MySQL 8.4 on 127.0.0.1:3306 (db `news_terminal`, user `news` already created), uv at `/home/jorgencarbajal/.local/bin/uv`, Node 22.22 / npm 9.2, user `jorgencarbajal`. App path: `/home/jorgencarbajal/apps/news_terminal` (repo clone). Port 8000 belongs to another app (jobs.jorgecarbajal.dev) and 3000 to the portfolio; **use 8010**.

`markets-api.service`:
```
[Unit]
Description=markets.jorgecarbajal.dev API + site
After=network.target mysql.service
Wants=mysql.service

[Service]
User=jorgencarbajal
WorkingDirectory=/home/jorgencarbajal/apps/news_terminal/web
EnvironmentFile=/home/jorgencarbajal/apps/news_terminal/web/.env
ExecStart=/home/jorgencarbajal/.local/bin/uv run --frozen uvicorn markets_api.main:app --host 127.0.0.1 --port 8010 --workers 2
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Cloudflare tunnel (locally managed, `/etc/cloudflared/config.yml`, tunnel `43003aba-b205-4385-b27c-087186f03a38`): add **above** the `http_status:404` catch-all:
```yaml
  - hostname: markets.jorgecarbajal.dev
    service: http://localhost:8010
```

`DEPLOY.md` steps, in order: clone the repo to the app path → `cd web && uv sync --frozen` → create `web/.env` (chmod 600; MYSQL_PORT=3306) → `uv run python -m markets_api.load_seed` → `cd frontend && npm ci && npm run build` → copy the unit to `/etc/systemd/system/`, `sudo systemctl daemon-reload && sudo systemctl enable --now markets-api` → `curl -s localhost:8010/api/health` → edit cloudflared config → `cloudflared tunnel route dns 43003aba-b205-4385-b27c-087186f03a38 markets.jorgecarbajal.dev` → `sudo systemctl restart cloudflared` → open https://markets.jorgecarbajal.dev. Plus an "update" section (`git pull`, re-run load_seed if `web/seed` changed, `npm run build` if frontend changed, `sudo systemctl restart markets-api`) and a "logs" section (`journalctl -u markets-api -f`).

Add a short "Later: live daily version" section to `ARCHITECTURE.md`: a systemd timer on Kepler that fetches the day's news + VIX, scores it, and upserts one row per variant into `index_daily` and one into `vix_daily`; the API needs no changes.

## 11. Done means

- `uv run python scripts/export_site_seed.py` passes its guards and writes `web/seed/`.
- `load_seed` loads every table; row counts printed.
- Every `/api/*` route returns data; `/api/results` shows all −0.115 / core −0.112, n = 2855; `/api/events/covid` shows r(all) −0.45, r(core) −0.44.
- `npm run build` succeeds with no TypeScript errors; FastAPI serves the built site; `/event/svb` works on hard refresh.
- No headline text anywhere in `web/` (grep the seed for a few known headline fragments from the `examples` column to prove it).
- `.gitignore` covers `web/.env`, `web/frontend/node_modules/`, `web/frontend/dist/`, `web/.venv/`.
- Don't commit or push. At the end, list what I need to commit and the deploy steps.
