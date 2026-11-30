"""One shared SQLAlchemy engine for the app and the seed loader.

Connection settings come from web/.env (see .env.example). The URL is built with
URL.create(), which escapes the password, so characters like ! @ : / are safe.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine

WEB_DIR = Path(__file__).resolve().parent.parent  # .../web
load_dotenv(WEB_DIR / ".env")


def make_engine() -> Engine:
    url = URL.create(
        "mysql+pymysql",
        username=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        host=os.environ.get("MYSQL_HOST", "127.0.0.1"),
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        database=os.environ["MYSQL_DB"],
        query={"charset": "utf8mb4"},
    )
    # pool_pre_ping: test a pooled connection before using it, so a MySQL restart
    # (or a dropped SSH tunnel in dev) doesn't surface as an error on the next request.
    # pool_recycle: replace connections older than an hour (MySQL closes idle ones after 8 h).
    return create_engine(url, pool_pre_ping=True, pool_recycle=3600)


engine = make_engine()
