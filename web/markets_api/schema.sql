-- markets.jorgecarbajal.dev: MySQL 8.4 schema
--
-- Loaded by `python -m markets_api.load_seed` (statements are split on the
-- semicolon at the end of each one, so comments here never contain one).
--
-- Two kinds of tables:
--   time series  index_daily, vix_daily: one row per market session. A later
--                daily job only has to INSERT ... ON DUPLICATE KEY UPDATE one
--                new row per variant into index_daily and one into vix_daily.
--                Nothing else changes and the API needs no edits.
--   events       events and its child tables: the 8 event deep dives. Fixed
--                backfill results, reloaded from web/seed/ when they change.
--
-- No headline text is stored anywhere (the headlines are licensed).

-- The fear/greed index: one row per (session, variant).
-- variant 'all' uses every headline, 'core' drops templates, trading halts,
-- analyst ratings and earnings headlines.
-- score       = mean FinBERT score (p_pos - p_neg) of the session's headlines
-- z           = score as a z-score against the previous 126 sessions
-- index_0_100 = normal CDF of z, times 100 (50 = normal, low = fear, high = greed)
-- z and index_0_100 are NULL for the first 126 sessions (no history yet).
CREATE TABLE IF NOT EXISTS index_daily (
    session_date DATE                 NOT NULL,
    variant      ENUM('all', 'core')  NOT NULL,
    n_articles   INT                  NOT NULL,
    score        DOUBLE               NOT NULL,
    z            DOUBLE               NULL,
    index_0_100  DOUBLE               NULL,
    PRIMARY KEY (session_date, variant)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- VIX daily close from FRED (VIXCLS). Market holidays have no row.
CREATE TABLE IF NOT EXISTS vix_daily (
    obs_date  DATE          NOT NULL PRIMARY KEY,
    vix_close DECIMAL(6, 2) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- The 8 events. chart_* is the index-vs-VIX window, topic_* the window the
-- topic model was fit on. hover and summary are drafted text (web/events.toml).
CREATE TABLE IF NOT EXISTS events (
    slug          VARCHAR(32)   NOT NULL PRIMARY KEY,
    name          VARCHAR(80)   NOT NULL,
    event_day     DATE          NOT NULL,
    chart_start   DATE          NOT NULL,
    chart_end     DATE          NOT NULL,
    topic_start   DATE          NOT NULL,
    topic_end     DATE          NOT NULL,
    hover         VARCHAR(160)  NOT NULL,
    summary       TEXT          NOT NULL,
    vix_peak      DECIMAL(6, 2) NOT NULL,
    vix_peak_date DATE          NOT NULL,
    sort_order    INT           NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Pearson r between daily changes in the index z-score and daily changes in
-- the VIX close, same session, inside each event's chart window.
CREATE TABLE IF NOT EXISTS event_stats (
    slug    VARCHAR(32)          NOT NULL,
    variant ENUM('all', 'core')  NOT NULL,
    r       DOUBLE               NOT NULL,
    p       DOUBLE               NOT NULL,
    n       INT                  NOT NULL,
    PRIMARY KEY (slug, variant),
    CONSTRAINT fk_stats_event FOREIGN KEY (slug) REFERENCES events (slug)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- The 5 topics per event that pulled the core index down most in the week
-- before the event (BERTopic). top_rank 1 = pulled down most.
-- pull = headline count x (topic tone - window average tone), negative = drags the index down.
CREATE TABLE IF NOT EXISTS event_topics (
    slug       VARCHAR(32)  NOT NULL,
    topic_id   INT          NOT NULL,
    top_rank   TINYINT      NOT NULL,
    keywords   VARCHAR(200) NOT NULL,
    size       INT          NOT NULL,
    mean_score DOUBLE       NOT NULL,
    pull       DOUBLE       NOT NULL,
    PRIMARY KEY (slug, topic_id),
    UNIQUE KEY uq_topic_rank (slug, top_rank),
    CONSTRAINT fk_topics_event FOREIGN KEY (slug) REFERENCES events (slug)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Weekly share of each top topic. week_end is the Friday that ends the week.
-- share = topic headlines / all core headlines that week (0-1).
-- mean_score = the topic's tone that week, NULL when it had no headlines.
CREATE TABLE IF NOT EXISTS event_topic_weeks (
    slug       VARCHAR(32) NOT NULL,
    topic_id   INT         NOT NULL,
    week_end   DATE        NOT NULL,
    n          INT         NOT NULL,
    share      DOUBLE      NOT NULL,
    mean_score DOUBLE      NULL,
    PRIMARY KEY (slug, topic_id, week_end),
    CONSTRAINT fk_weeks_topic FOREIGN KEY (slug, topic_id) REFERENCES event_topics (slug, topic_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Full-sample index-vs-VIX tests (results/vix_tests__v1.csv).
-- lag_days k = index change today vs. VIX change k sessions later.
-- (Named lag_days because LAG is a reserved word in MySQL 8: it is a window function.)
CREATE TABLE IF NOT EXISTS vix_tests (
    variant      VARCHAR(20) NOT NULL,
    drop_late    BOOLEAN     NOT NULL,
    lag_days     TINYINT     NOT NULL,
    method       VARCHAR(10) NOT NULL,
    drop_extreme BOOLEAN     NOT NULL,
    n            INT         NOT NULL,
    r            DOUBLE      NOT NULL,
    p            DOUBLE      NOT NULL,
    PRIMARY KEY (variant, drop_late, lag_days, method, drop_extreme)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Key/value facts about the loaded data (data_through, versions, export time).
CREATE TABLE IF NOT EXISTS meta (
    k VARCHAR(40)  NOT NULL PRIMARY KEY,
    v VARCHAR(200) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
