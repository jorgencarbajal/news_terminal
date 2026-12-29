import os
import psycopg

from pathlib import Path
from psycopg.types.json import Jsonb
from datetime import date, datetime
from dotenv import load_dotenv
from dataclasses import asdict

from news_terminal.record import Record

load_dotenv()

SCHEMA = Path(__file__).parent / "schema.sql"


def connect() -> psycopg.Connection:
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10)


def create_tables() -> None:
    """
    create tables based on the contents for the schema.sql file
    """
    with connect() as conn:
        conn.execute(SCHEMA.read_text())


def insert_record(conn: psycopg.Connection, record: Record, version: str) -> bool:
    """
    Given a connection, record, and version, expand the record and insert all its contents into the database
    """
    row = asdict(record) | {"version": version}
    cur = conn.execute(
        """
        INSERT INTO articles (source, source_id, version, url, headline, body, summary,
                              author, tickers, tags, published_at, collected_at, text_hash)
        VALUES (%(source)s, %(source_id)s, %(version)s, %(url)s, %(headline)s, %(body)s,
                %(summary)s, %(author)s, %(tickers)s, %(tags)s, %(published_at)s,
                %(collected_at)s, %(text_hash)s)
        ON CONFLICT (source, source_id, version) DO NOTHING
        """,
        row,
    )
    return cur.rowcount == 1


def insert_or_merge_tags(conn: psycopg.Connection, record: Record, version: str) -> bool:
    """
    Insert a record; if it's already saved, add any tags it doesn't have yet. Returns True if a row was added or changed.
    """
    row = asdict(record) | {"version": version}
    cur = conn.execute(
        """
        INSERT INTO articles (source, source_id, version, url, headline, body, summary,
                              author, tickers, tags, published_at, collected_at, text_hash)
        VALUES (%(source)s, %(source_id)s, %(version)s, %(url)s, %(headline)s, %(body)s,
                %(summary)s, %(author)s, %(tickers)s, %(tags)s, %(published_at)s,
                %(collected_at)s, %(text_hash)s)
        ON CONFLICT (source, source_id, version) DO UPDATE
            SET tags = ARRAY(SELECT DISTINCT unnest(articles.tags || EXCLUDED.tags))
            WHERE NOT articles.tags @> EXCLUDED.tags
        """,
        row,
    )
    return cur.rowcount == 1


def saved_ids(conn: psycopg.Connection, source: str, version: str) -> set[str]:
    """
    Given a db conection, fed source, and version, fetch all source_id's from the database
    """
    rows = conn.execute(
        "SELECT source_id from articles WHERE source = %s AND version = %s",
        (source, version),
    ).fetchall()
    return {r[0] for r in rows}


def newest_x_id(conn: psycopg.Connection, handle: str) -> int | None:
    """
    Given a db connection and an X handle, return the newest saved post ID for that account, or None if none is saved yet
    """
    row = conn.execute(
        "SELECT max(source_id::bigint) FROM articles WHERE source = 'x' AND lower(author) = lower(%s)",
        (handle,),
    ).fetchone()
    return row[0]


def insert_observation(conn: psycopg.Connection, source: str, series: str, obs_date: date,
                       value: float | None, vintage: date, version: str) -> bool:
    """
    Save one number unless it equals the latest saved value for the same source, series, day and version. Returns True if a row was added.
    """
    cur = conn.execute(
        """
        INSERT INTO observations (source, series, obs_date, value, vintage, version, collected_at)
        SELECT %(source)s, %(series)s, %(obs_date)s, %(value)s::double precision, %(vintage)s, %(version)s, now()
        WHERE %(value)s::double precision IS DISTINCT FROM (
            SELECT value FROM observations
            WHERE source = %(source)s AND series = %(series)s AND obs_date = %(obs_date)s AND version = %(version)s
            ORDER BY vintage DESC LIMIT 1
        )
        ON CONFLICT (source, series, obs_date, vintage, version) DO NOTHING
        """,
        {"source": source, "series": series, "obs_date": obs_date, "value": value,
         "vintage": vintage, "version": version},
    )
    return cur.rowcount == 1


def insert_auction(conn: psycopg.Connection, auction: dict, version: str) -> bool:
    """
    Save one auction's results (key columns plus the full record as JSON) unless it's already saved. Returns True if a row was added.
    """
    row = auction | {"raw": Jsonb(auction["raw"]), "version": version}
    cur = conn.execute(
        """
        INSERT INTO auctions (cusip, auction_date, issue_date, security_type, security_term, offering_amount,
                              high_yield, high_rate, investment_rate, bid_to_cover, dealers_awarded,
                              indirect_awarded, direct_awarded, soma_awarded, raw, version, collected_at)
        VALUES (%(cusip)s, %(auction_date)s, %(issue_date)s, %(security_type)s, %(security_term)s,
                %(offering_amount)s, %(high_yield)s, %(high_rate)s, %(investment_rate)s, %(bid_to_cover)s,
                %(dealers_awarded)s, %(indirect_awarded)s, %(direct_awarded)s, %(soma_awarded)s,
                %(raw)s, %(version)s, now())
        ON CONFLICT (cusip, auction_date, version) DO NOTHING
        """,
        row,
    )
    return cur.rowcount == 1


def insert_prices(conn: psycopg.Connection, rows: list[tuple], timeframe: str, source: str, version: str) -> int:
    """
    Save many price bars at once, skipping any already saved. Returns how many rows were added.
    """
    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO prices (symbol, start_at, open, high, low, close, volume, trades, vwap,
                            timeframe, source, version, collected_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
        ON CONFLICT DO NOTHING
        """,
        [row + (timeframe, source, version) for row in rows],
    )
    return cur.rowcount


def insert_corporate_actions(conn: psycopg.Connection, actions: list[dict], source: str, version: str) -> int:
    """
    Save many corporate actions (splits, dividends, mergers, ...) at once, skipping any already saved. Returns how many rows were added.
    """
    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO corporate_actions (source_id, action_type, symbol, process_date, ex_date, raw, 
                                        source, version, collected_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now())
        ON CONFLICT DO NOTHING
        """,
        [(a["source_id"], a["action_type"], a["symbol"], a["process_date"], a["ex_date"], Jsonb(a["raw"]), source, version) for a in actions],
    )
    return cur.rowcount


def insert_internals(conn: psycopg.Connection, rows: list[tuple], timeframe: str, measured_at: datetime, version: str) -> int:
    """
    Save one moment's market internals, skipping any already saved. Returns how many rows were added.
    """
    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO internals (exchange, measure, value, timeframe, measured_at, version, calculated_at)
        VALUES (%s, %s, %s, %s, %s, %s, now())
        ON CONFLICT DO NOTHING
        """,
        [row + (timeframe, measured_at, version) for row in rows],
    )
    return cur.rowcount


def replace_market_days(conn: psycopg.Connection, rows: list[tuple], start: date) -> int:
    """
    Replace the saved market days from start onward with the newly pulled ones. Returns how many rows were saved; an empty pull changes nothing.
    """
    if not rows:
        return 0
    cur = conn.cursor()
    cur.execute("DELETE from market_days WHERE day >= %s", (start, ))
    cur.executemany(
        "INSERT INTO market_days (day, open_at, close_at, collected_at) VALUES (%s, %s, %s, now())",
        rows,
    )
    return cur.rowcount