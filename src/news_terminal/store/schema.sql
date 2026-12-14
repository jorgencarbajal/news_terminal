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