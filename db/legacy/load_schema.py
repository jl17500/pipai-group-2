"""Create the tables in schema.sql on the Railway Postgres database.

Reads DATABASE_URL from the environment, or from a .env file in the
repository root. Running it again is safe. Existing rows are left in place.

    python -m db.legacy.load_schema
"""

from pathlib import Path

import psycopg
from psycopg import ClientCursor

from backend.database import database_url

TABLES = ("scent_ratings",)


def main():
    url = database_url()
    if "railway.internal" in url:
        raise SystemExit(
            "That URL only works inside Railway. Use the public database URL."
        )

    sql = Path(__file__).with_name("schema.sql").read_text()
    with psycopg.connect(url, cursor_factory=ClientCursor) as conn:
        conn.execute(sql)
        for table in TABLES:
            count = conn.execute(f"select count(*) from {table}").fetchone()[0]
            print(f"{table}: {count} rows")


if __name__ == "__main__":
    main()
