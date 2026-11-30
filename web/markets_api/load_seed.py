"""Create the tables and load web/seed/*.csv into MySQL. Safe to rerun.

Run from web/:
    uv run python -m markets_api.load_seed           # create tables if missing, replace all rows
    uv run python -m markets_api.load_seed --reset   # DROP the tables first (after a schema change)

Uses the stdlib csv module (no pandas on the server). The deletes and inserts
run in one transaction: if any insert fails, the old rows stay. (CREATE/DROP
TABLE can't be rolled back in MySQL: DDL commits implicitly.)
"""

import argparse
import csv
from pathlib import Path

from sqlalchemy import text

from markets_api.db import WEB_DIR, engine

SEED_DIR = WEB_DIR / "seed"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# (table, csv file, {csv column: table column} renames). Parents before children:
# rows are inserted in this order and deleted in reverse.
TABLES = [
    ("meta", "meta.csv", {}),
    ("index_daily", "index_daily.csv", {}),
    ("vix_daily", "vix_daily.csv", {}),
    ("vix_tests", "vix_tests.csv", {"lag": "lag_days"}),
    ("events", "events.csv", {}),
    ("event_stats", "event_stats.csv", {}),
    ("event_topics", "event_topics.csv", {}),
    ("event_topic_weeks", "event_topic_weeks.csv", {}),
]
BOOL_COLUMNS = {"drop_late", "drop_extreme"}


def read_rows(filename: str, renames: dict[str, str]) -> list[dict]:
    """Read one seed CSV into dicts: empty string -> NULL, 'True'/'False' -> 1/0."""
    with open(SEED_DIR / filename, encoding="utf-8", newline="") as f:
        rows = []
        for raw in csv.DictReader(f):
            row = {}
            for col, value in raw.items():
                col = renames.get(col, col)
                if value == "":
                    value = None
                elif col in BOOL_COLUMNS:
                    value = 1 if value == "True" else 0
                row[col] = value
            rows.append(row)
    return rows


def schema_statements() -> list[str]:
    """Split schema.sql into statements, dropping comment-only chunks."""
    statements = []
    for chunk in SCHEMA_PATH.read_text(encoding="utf-8").split(";"):
        code = "\n".join(line for line in chunk.splitlines() if not line.strip().startswith("--"))
        if code.strip():
            statements.append(code.strip())
    return statements


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="drop all tables first")
    args = parser.parse_args()

    with engine.begin() as conn:  # one transaction: commit at the end, roll back on error
        if args.reset:
            for table, _, _ in reversed(TABLES):
                conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
            print("dropped all tables")

        for statement in schema_statements():
            conn.execute(text(statement))

        # children first, so foreign keys never point at a missing parent
        for table, _, _ in reversed(TABLES):
            conn.execute(text(f"DELETE FROM {table}"))

        for table, filename, renames in TABLES:
            rows = read_rows(filename, renames)
            columns = list(rows[0].keys())
            insert = text(
                f"INSERT INTO {table} ({', '.join(columns)}) "
                f"VALUES ({', '.join(':' + c for c in columns)})"
            )
            conn.execute(insert, rows)  # a list of dicts -> executemany (bulk insert)
            print(f"  {table:20s} {len(rows):6d} rows")

    print("seed loaded")


if __name__ == "__main__":
    main()
