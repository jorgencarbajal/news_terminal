"""Every SQL statement the API runs, in one place.

Plain SQL with named parameters (:start, :slug ...). SQLAlchemy's text() sends
them as bound parameters, never pasted into the string, so there's no SQL injection.
"""

from sqlalchemy import text

# --- index + VIX series ----------------------------------------------------------
# Two trailing averages, both computed with window functions over the FULL
# index_daily table first (CTE `smoothed`), and only then filtered to the
# requested dates. Filtering first would make the first sessions of every
# window average over fewer days. An average is NULL unless every session in
# its frame has a value (same as pandas .rolling(n).mean() in the notebook).
#   smooth      5 sessions (~1 week): the event pages, same as the class figures
#   smooth_long 21 sessions (~1 month): the 2015-2026 home timeline, which is
#               unreadable at 5 sessions when zoomed all the way out
# Sessions before the index has 126 days of history (index_0_100 NULL) are skipped.
SERIES = text("""
WITH smoothed AS (
    SELECT session_date,
           variant,
           index_0_100,
           AVG(index_0_100)   OVER w5  AS avg_5,
           COUNT(index_0_100) OVER w5  AS n_5,
           AVG(index_0_100)   OVER w21 AS avg_21,
           COUNT(index_0_100) OVER w21 AS n_21
    FROM index_daily
    WINDOW w5  AS (PARTITION BY variant ORDER BY session_date
                   ROWS BETWEEN 4 PRECEDING AND CURRENT ROW),
           w21 AS (PARTITION BY variant ORDER BY session_date
                   ROWS BETWEEN 20 PRECEDING AND CURRENT ROW)
)
SELECT s.session_date,
       s.variant,
       s.index_0_100,
       CASE WHEN s.n_5  = 5  THEN s.avg_5  END AS smooth,
       CASE WHEN s.n_21 = 21 THEN s.avg_21 END AS smooth_long,
       v.vix_close
FROM smoothed AS s
LEFT JOIN vix_daily AS v ON v.obs_date = s.session_date
WHERE s.session_date BETWEEN :start AND :end
  AND s.index_0_100 IS NOT NULL
ORDER BY s.session_date, s.variant
""")

# --- one day ------------------------------------------------------------------------
# The requested date, or the closest earlier session if it isn't one (weekend, holiday).
NEAREST_SESSION = text("""
SELECT MAX(session_date) AS session_date
FROM index_daily
WHERE session_date <= :day
  AND index_0_100 IS NOT NULL
""")

DAY = text("""
SELECT i.variant, i.index_0_100, i.z, i.n_articles, v.vix_close
FROM index_daily AS i
LEFT JOIN vix_daily AS v ON v.obs_date = i.session_date
WHERE i.session_date = :day
ORDER BY i.variant
""")

# --- events -----------------------------------------------------------------------
# One row per event: r for both variants pivoted into columns with conditional
# aggregation (MAX(CASE ...)), plus the core index on the event day.
EVENT_LIST = text("""
SELECT e.slug,
       e.name,
       e.event_day,
       e.chart_start,
       e.chart_end,
       e.hover,
       e.vix_peak,
       e.vix_peak_date,
       MAX(CASE WHEN s.variant = 'all'  THEN s.r END) AS r_all,
       MAX(CASE WHEN s.variant = 'core' THEN s.r END) AS r_core,
       MAX(i.index_0_100)                              AS core_on_day
FROM events AS e
JOIN event_stats AS s ON s.slug = e.slug
LEFT JOIN index_daily AS i ON i.session_date = e.event_day AND i.variant = 'core'
GROUP BY e.slug
ORDER BY e.sort_order
""")

EVENT = text("""
SELECT slug, name, event_day, chart_start, chart_end, topic_start, topic_end,
       hover, summary, vix_peak, vix_peak_date, sort_order
FROM events
WHERE slug = :slug
""")

# previous / next event by sort_order, for the links at the bottom of an event page
EVENT_NEIGHBORS = text("""
SELECT
    (SELECT slug FROM events WHERE sort_order < :order ORDER BY sort_order DESC LIMIT 1) AS prev_slug,
    (SELECT slug FROM events WHERE sort_order > :order ORDER BY sort_order ASC  LIMIT 1) AS next_slug
""")

EVENT_STATS = text("""
SELECT variant, r, p, n
FROM event_stats
WHERE slug = :slug
ORDER BY variant
""")

EVENT_TOPICS = text("""
SELECT topic_id, top_rank, keywords, size, mean_score, pull
FROM event_topics
WHERE slug = :slug
ORDER BY top_rank
""")

EVENT_TOPIC_WEEKS = text("""
SELECT w.week_end, w.topic_id, t.top_rank, w.n, w.share, w.mean_score
FROM event_topic_weeks AS w
JOIN event_topics AS t ON t.slug = w.slug AND t.topic_id = w.topic_id
WHERE w.slug = :slug
ORDER BY w.week_end, t.top_rank
""")

# --- full-sample result ---------------------------------------------------------------
# The home page table: same-day Pearson, all sessions kept, no outlier trimming.
RESULTS = text("""
SELECT variant, r, p, n
FROM vix_tests
WHERE method = 'pearson'
  AND lag_days = 0
  AND drop_late = FALSE
  AND drop_extreme = FALSE
  AND variant IN ('all', 'core')
ORDER BY variant
""")

META = text("SELECT k, v FROM meta")

FIRST_SESSION = text("SELECT MIN(session_date) AS d FROM index_daily WHERE index_0_100 IS NOT NULL")

LATEST_SESSION = text("SELECT MAX(session_date) AS d FROM index_daily WHERE index_0_100 IS NOT NULL")

HEALTH = text("SELECT 1")
