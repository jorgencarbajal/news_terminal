CREATE TABLE IF NOT EXISTS articles (
    id            BIGSERIAL PRIMARY KEY,
    source        TEXT NOT NULL,
    source_id     TEXT NOT NULL,
    version       TEXT NOT NULL,
    url           TEXT NOT NULL,
    headline      TEXT NOT NULL,
    body          TEXT NOT NULL DEFAULT '',
    summary       TEXT NOT NULL DEFAULT '',
    author        TEXT NOT NULL DEFAULT '',
    tickers       TEXT[] NOT NULL DEFAULT '{}',
    tags          TEXT[] NOT NULL DEFAULT '{}',
    published_at  TIMESTAMPTZ,
    collected_at  TIMESTAMPTZ NOT NULL,
    text_hash     TEXT NOT NULL,
    UNIQUE (source, source_id, version)
);

CREATE TABLE IF NOT EXISTS observations (
    id            BIGSERIAL PRIMARY KEY,
    source        TEXT NOT NULL,
    series        TEXT NOT NULL,
    obs_date      DATE NOT NULL,
    value         DOUBLE PRECISION,
    vintage       DATE NOT NULL,
    version       TEXT NOT NULL,
    collected_at  TIMESTAMPTZ NOT NULL,
    UNIQUE (source, series, obs_date, vintage, version)
);

CREATE TABLE IF NOT EXISTS auctions (
    id                BIGSERIAL PRIMARY KEY,
    cusip             TEXT NOT NULL,
    auction_date      DATE NOT NULL,
    issue_date        DATE,
    security_type     TEXT NOT NULL,
    security_term     TEXT NOT NULL,
    offering_amount   BIGINT,
    high_yield        DOUBLE PRECISION,
    high_rate         DOUBLE PRECISION,
    investment_rate   DOUBLE PRECISION,
    bid_to_cover      DOUBLE PRECISION,
    dealers_awarded   BIGINT,
    indirect_awarded  BIGINT,
    direct_awarded    BIGINT,
    soma_awarded      BIGINT,
    raw               JSONB NOT NULL,
    version           TEXT NOT NULL,
    collected_at      TIMESTAMPTZ NOT NULL,
    UNIQUE (cusip, auction_date, version)
);

CREATE TABLE IF NOT EXISTS prices (
    symbol              TEXT NOT NULL,
    timeframe           TEXT NOT NULL,
    start_at            TIMESTAMPTZ NOT NULL,
    open                DOUBLE PRECISION NOT NULL,
    high                DOUBLE PRECISION NOT NULL,
    low                 DOUBLE PRECISION NOT NULL,
    close               DOUBLE PRECISION NOT NULL,
    volume              BIGINT NOT NULL,
    trades              INTEGER NOT NULL,
    vwap                DOUBLE PRECISION,
    source              TEXT NOT NULL,
    version             TEXT NOT NULL,
    collected_at        TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (symbol, timeframe, start_at, source, version)  
);

CREATE TABLE IF NOT EXISTS corporate_actions (
    source_id           TEXT NOT NULL,
    action_type         TEXT NOT NULL,
    symbol              TEXT NOT NULL,
    process_date        DATE NOT NULL,
    ex_date             DATE,
    raw                 JSONB NOT NULL,
    source              TEXT NOT NULL,
    version             TEXT NOT NULL,
    collected_at        TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (source, source_id, version)
);

CREATE TABLE IF NOT EXISTS internals (
    timeframe           TEXT NOT NULL,
    measured_at         TIMESTAMPTZ NOT NULL,
    exchange            TEXT NOT NULL,
    measure             TEXT NOT NULL,
    value               DOUBLE PRECISION NOT NULL,
    version             TEXT NOT NULL,
    calculated_at       TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (timeframe, measured_at, exchange, measure, version)
);

CREATE TABLE IF NOT EXISTS homepage_tickers (
    symbol              TEXT PRIMARY KEY,
    position            INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS market_days (
    day                 DATE PRIMARY KEY,
    open_at             TIMESTAMPTZ NOT NULL,
    close_at            TIMESTAMPTZ NOT NULL,
    collected_at        TIMESTAMPTZ NOT NULL
);