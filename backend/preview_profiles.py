"""Optional private preview fixtures. All data lives in a separate PostgreSQL schema."""
from pathlib import Path

from random import Random

import psycopg
from psycopg import sql
from flask import jsonify

from backend.library_api import CATALOG, CATEGORIES, create_matches, state, valid_stars
from backend.database import database_url
from model.survey_model import GRIDS

PREVIEW_SCHEMA = sql.Identifier("scentbook_demo")

# The original sample columns follow the first four profiles. None means the scent has not been rated.
PROFILES = {
    "maya": ("Fresh", "Bergamot & mint", [1, 3, 2, 4]),
    "iris": ("Floral", "Rose & jasmine", [2, 1, 4, 3]),
    "theo": ("Woody", "Cedar & sandalwood", [2, 4, 1, 3]),
    "luna": ("Sweet", "Vanilla & coconut", [3, 2, 4, 1]),
    "zoe": ("Fresh", "Citrus & linen", [1, 2, 4, 3]),
    "kai": ("Woody", "Oud & smoke", [4, 3, 1, 2]),
    "nina": ("Floral", "Peony & green tea", [3, 1, 2, 4]),
    "remy": ("Sweet", "Caramel & coffee", [2, 4, 3, 1]),
}
SAMPLES = [
    ("B0C4CG4NCZ", 5, 4, 4.5, 3),                  # Bal d'Afrique
    ("care-4439539646534", 4, 5, 3, 3.5),           # Detox Shampoo
    ("care-538465337388", 2, 3, 2.5, 5),            # Brazilian Bum Bum Cream
    ("B00XYM5Q2I", 3.5, 2, 5, 2.5),                 # Oud Wood
    ("care-10186803052874", 3, 4, 2, 4.5),           # Honey Infused Hair Oil
    ("B001DTSDEM", 3.5, 5, 2.5, 4),                 # Roses
    ("care-6630346915889", 4.5, 3.5, 5, 2),         # Bergamot & Hinoki
    ("care-6562357117030", 2.5, 3, 2, 5),           # Cheirosa 62
    ("care-7677398155361", 5, 3.5, None, None),
    ("care-7934503125062", None, 4.5, None, 3.5),
    ("care-9072936747258", 4, None, 4.5, None),
    ("care-8948005437614", None, None, 3, 4.5),
    ("care-7671434018913", 4.5, None, 4, None),
    ("care-4969962537004", None, 4.5, None, 4),
]
SAVED = {
    "maya": ["B00APOPOKC", "care-7306028351671", "B07DFC7RBL", "care-8948051837102", "B00NX64AF4"],
    "iris": ["B0B8V1FD2D", "care-6694127632486", "B000VWP3GS", "care-6709437694022", "care-9843283844"],
    "theo": ["B086H7JC8V", "care-8895355945210", "B083GNLFD9", "care-8947985776814", "B00APOPOKC"],
    "luna": ["B01AXR1MLK", "care-9843279556", "B08RP96KFQ", "care-7091182731334", "care-10243017113930"],
}


def expand_library(db, name, i, ranks):
    """Add a repeatable selection once, preserving earlier edits, removals and saves."""
    # Profiles seeded before the catalog update need only the three new categories.
    previous = db.execute("select 1 from fixture_updates where profile_id=%s and version=2",
                          (name,)).fetchone()
    added = db.execute("""insert into fixture_updates (profile_id, version) values (%s, 3)
                          on conflict do nothing returning version""", (name,)).fetchone()
    if not added:
        return
    categories = {"aftershave", "soap", "styling"} if previous else set(CATEGORIES.values())
    rng = Random(f"library-3-{name}")
    prefs = dict(zip(("fresh", "floral", "woody", "sweet"), ranks))
    excluded = {row[0] for row in db.execute(
        "select product_id from shelf where profile_id=%s", (name,))}
    excluded.update(SAVED.get(name, []))
    if name in SAVED:
        excluded.update(row[0] for row in SAMPLES)
    products = {p["id"]: p for p in CATALOG}
    shared = [] if previous else [row[0] for row in SAMPLES[:8]] + ["care-tide-original"]
    to_rate = [products[pid] for pid in shared if pid not in excluded]
    excluded.update(shared)
    to_save = []
    for category in sorted(categories):
        pool = [p for p in CATALOG if p["category"] == category and p["id"] not in excluded]
        rng.shuffle(pool)
        # Keep a priced example in the wishlist wherever possible.
        pool.sort(key=lambda p: not p.get("offers"))
        to_save.extend(pool[:1])
        to_rate.extend(rng.sample(pool[1:], min(max(0, len(pool) - 1), 2 + i % 3)))
    rng.shuffle(to_rate)
    for j, p in enumerate(to_rate):
        base = (4.5, 3.5, 2.5, 1.5)[prefs[p["family"]] - 1]
        stars = max(.5, min(5, base + rng.choice([-1, -.5, 0, .5, 1])))
        db.execute("""insert into shelf(profile_id,product_id,stars,rated_at)
                      values (%s,%s,%s,now() - %s * interval '1 hour')""",
                   (name, p["id"], stars, j * 17 + i + 1))
    for j, p in enumerate(to_save):
        db.execute("""insert into shelf(profile_id,product_id,saved_at)
                      values (%s,%s,now() - %s * interval '1 day')""", (name, p["id"], j + 5))


def seed(db):
    db.execute("select pg_advisory_xact_lock(181027)")
    db.execute(sql.SQL("create schema if not exists {}").format(PREVIEW_SCHEMA))
    db.execute(sql.SQL("set local search_path to {}").format(PREVIEW_SCHEMA))
    db.execute((Path(__file__).resolve().parents[1] / "db" / "ratings_schema.sql").read_text(encoding="utf8"))
    db.execute("""create table if not exists fixture_updates
                  (profile_id text, version integer, primary key(profile_id,version))""")
    for i, (name, (_, _, ranks)) in enumerate(PROFILES.items()):
        created = db.execute("""insert into profiles (id,username,sharing) values (%s,%s,true)
                                on conflict (id) do nothing returning id""", (name, name)).fetchone()
        db.execute("update profiles set email=%s where id=%s and email is null",
                   (name + "@example.invalid", name))
        if not created:
            expand_library(db, name, i, ranks)
            continue  # Keep edits, follow choices and quiz retakes through restarts.
        for j, (pid, *stars) in enumerate(SAMPLES):
            if i >= len(stars) or stars[i] is None:
                continue
            if pid not in CATEGORIES or not valid_stars(stars[i]):
                raise ValueError(pid)
            db.execute("""insert into shelf(profile_id,product_id,stars,rated_at)
                          values (%s,%s,%s,now() - %s * interval '1 hour')""",
                       (name, pid, stars[i], ((j + i*3) % len(SAMPLES))*29 + i + 1))
        for j, pid in enumerate(SAVED.get(name, [])):
            if pid not in CATEGORIES:
                raise ValueError(pid)
            db.execute("""insert into shelf(profile_id,product_id,saved_at)
                          values (%s,%s,now() - %s * interval '1 day')""", (name, pid, j))
        expand_library(db, name, i, ranks)
        answers = dict(gender="Prefer not to say", age_range="25-35", employment="Professional", wear_frequency="Everyday")
        answers.update({f"{group}_{opt}": rank for group, options in GRIDS.items()
                        for opt, rank in zip(options, ranks)})
        create_matches(db, name, None, {"answers": answers})
        # Link the new profile to each existing test profile.
        db.execute("insert into follows select %s, id from profiles where id<>%s and sharing", (name, name))
        db.execute("insert into follows select id, %s from profiles where id<>%s", (name, name))


def dispatch(fn, name, data):
    if name not in PROFILES or fn.__name__ not in {
        "profile", "rate", "bookmark", "matches", "purchase", "report", "follow", "sharing"
    }:
        raise ValueError("Choose a test profile.")
    with psycopg.connect(database_url(), connect_timeout=5) as db:
        db.execute(sql.SQL("set local search_path to {}").format(PREVIEW_SCHEMA))
        row = db.execute("select username,current_response from profiles where id=%s for update", (name,)).fetchone()
        if not row:
            raise ValueError("Test profile unavailable.")
        fn(db, name, *row, data)
        result = jsonify({**state(db, name), "isTest": True})
        result.headers["Cache-Control"] = "no-store"
        return result


def prepare(app, url, role="scentbook_runtime"):
    """Create the sample accounts as the database owner. The web role can only use them."""
    with app.app_context(), psycopg.connect(url, connect_timeout=5) as db:
        seed(db)
        if db.execute("select 1 from pg_roles where rolname=%s", (role,)).fetchone():
            for grant in ("usage on schema {}", "select, insert, update, delete on all tables in schema {}",
                          "usage on all sequences in schema {}"):
                db.execute(sql.SQL("grant " + grant + " to {}").format(PREVIEW_SCHEMA, sql.Identifier(role)))


def enable(app, *, create=True):
    if create:
        with app.app_context(), psycopg.connect(database_url(), connect_timeout=5) as db:
            seed(db)
    app.config["PREVIEW_HANDLER"] = dispatch
    app.config["PREVIEW_PROFILES"] = [
        dict(name=name, family=family, notes=notes) for name, (family, notes, _) in PROFILES.items()
    ]
