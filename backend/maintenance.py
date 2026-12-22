"""Run migrations as owner and scheduled cleanup as the runtime role."""
import argparse
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql


def migrate(db):
    db.execute("select pg_advisory_xact_lock(181026)")
    db.execute((Path(__file__).resolve().parents[1] / "db/ratings_schema.sql").read_text(encoding="utf8"))


def reviewer(db, url):
    """Give a course reviewer a read-only login. Return its URL the first time, otherwise None."""
    link = None
    if not db.execute("select 1 from pg_roles where rolname='scentbook_reviewer'").fetchone():
        password = secrets.token_urlsafe(24)
        db.execute(sql.SQL("""create role scentbook_reviewer login nosuperuser nocreatedb nocreaterole noinherit
                              connection limit 10 password {}""").format(sql.Literal(password)))
        db.execute("alter role scentbook_reviewer set default_transaction_read_only = on")
        db.execute("alter role scentbook_reviewer set statement_timeout = '15s'")
        db.execute("alter role scentbook_reviewer set search_path = review")
        parts = urlsplit(url)
        link = urlunsplit(parts._replace(netloc=f"scentbook_reviewer:{password}@{parts.netloc.rsplit('@', 1)[-1]}"))
    db.execute((Path(__file__).resolve().parents[1] / "db/review_access.sql").read_text(encoding="utf8"))
    return link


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
    parser.add_argument("action", choices=["migrate", "cleanup", "test-accounts", "reviewer"])
    action = parser.parse_args().action
    if action == "test-accounts":
        from app import app
        from backend.preview_profiles import prepare
        prepare(app, os.environ["MIGRATION_DATABASE_URL"])
    elif action == "reviewer":
        url = os.environ["MIGRATION_DATABASE_URL"]
        with psycopg.connect(url, connect_timeout=5) as db:
            link = reviewer(db, url)
        print(link or "Views refreshed. The existing reviewer login still works.")
    elif action == "migrate":
        with psycopg.connect(os.environ["MIGRATION_DATABASE_URL"], connect_timeout=5) as db:
            migrate(db)
    else:
        from backend.security import connect
        with connect() as db:
            cleanup(db)
