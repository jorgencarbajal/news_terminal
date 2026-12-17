"""Quick look at what's in the articles table: counts per source/version and per tag, newest headlines, empty bodies.
Input: the database in DATABASE_URL (open the tunnel first on the laptop); output: a printed summary."""

from news_terminal.store import db

QUERIES = {
    "Rows per source and version": """
        SELECT source, version, count(*) FROM articles
        GROUP BY source, version ORDER BY source, version""",
    "Rows per tag": """
        SELECT tag, count(*) FROM articles, unnest(tags) AS tag
        GROUP BY tag ORDER BY count(*) DESC""",
    "10 newest": """
        SELECT published_at, source, headline FROM articles
        ORDER BY published_at DESC NULLS LAST LIMIT 10""",
    "Empty bodies": """
        SELECT source, url FROM articles WHERE body = '' AND source NOT IN ('cnbc')""",
    "10 newest EDGAR": """
        SELECT published_at, headline, tickers, length(body) FROM articles
        WHERE source = 'edgar_8k' ORDER BY published_at DESC LIMIT 10""",
}

with db.connect() as conn:
    for title, sql in QUERIES.items():
        print(f"\n== {title}")
        rows = conn.execute(sql).fetchall()
        for row in rows:
            print("  ", *row)
        if not rows:
            print("   (none)")
