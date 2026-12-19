"""Run migrations as owner and scheduled cleanup as the runtime role."""
import argparse
import os
from pathlib import Path

import psycopg


def migrate(db):
    db.execute("select pg_advisory_xact_lock(181026)")
    db.execute((Path(__file__).resolve().parents[1] / "db/ratings_schema.sql").read_text(encoding="utf8"))


def cleanup(db):
    from backend.security import erase
    db.execute("delete from profile_sessions where expires<=now()")
    db.execute("delete from request_limits where expires<=now()")
    guests = db.execute("""select id from profiles p where username is null
        and created_at < now()-interval '30 days'
        and not exists (select 1 from profile_sessions where profile_id=p.id)
        and not exists (select 1 from pilot_members where profile_id=p.id and expires>now())
        limit 500 for update skip locked""").fetchall()
    for uid, in guests:
        erase(db, uid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["migrate", "cleanup"])
    if parser.parse_args().action == "migrate":
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"], connect_timeout=5) as db:
            migrate(db)
    else:
        from backend.security import connect
        with connect() as db:
            cleanup(db)
