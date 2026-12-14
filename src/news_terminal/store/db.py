import os
import psycopg

from pathlib import Path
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