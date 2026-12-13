"""Optional private preview fixtures. All data lives in a separate PostgreSQL schema."""
from pathlib import Path

import psycopg
from flask import jsonify

from library_api import CATEGORIES, create_matches, state, valid_stars
from load_schema import database_url
from model.survey_model import GRIDS

# The four columns below follow this order. None means the scent has not been rated.
PROFILES = {
    "maya": ("Fresh", "Bergamot & mint", [1, 3, 2, 4]),
    "iris": ("Floral", "Rose & jasmine", [2, 1, 4, 3]),
    "theo": ("Woody", "Cedar & sandalwood", [2, 4, 1, 3]),
    "luna": ("Sweet", "Vanilla & coconut", [3, 2, 4, 1]),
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


def seed(db):
    db.execute("select pg_advisory_xact_lock(181027)")
    db.execute("create schema if not exists scentbook_demo")
    db.execute("set local search_path to scentbook_demo")
    db.execute(Path(__file__).with_name("ratings_schema.sql").read_text())
    for i, (name, (_, _, ranks)) in enumerate(PROFILES.items()):
        created = db.execute("""insert into profiles (id,username,sharing) values (%s,%s,true)
                                on conflict (id) do nothing returning id""", (name, name)).fetchone()
        if not created:
            continue  # Keep edits, follow choices and quiz retakes through restarts.
        for j, (pid, *stars) in enumerate(SAMPLES):
            if stars[i] is None:
                continue
            if pid not in CATEGORIES or not valid_stars(stars[i]):
                raise ValueError(pid)
            db.execute("""insert into shelf(profile_id,product_id,stars,rated_at)
                          values (%s,%s,%s,now() - %s * interval '1 hour')""",
                       (name, pid, stars[i], ((j + i*3) % len(SAMPLES))*29 + i + 1))
        for j, pid in enumerate(SAVED[name]):
            if pid not in CATEGORIES:
                raise ValueError(pid)
            db.execute("""insert into shelf(profile_id,product_id,saved_at)
                          values (%s,%s,now() - %s * interval '1 day')""", (name, pid, j))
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
        db.execute("set local search_path to scentbook_demo")
        row = db.execute("select username,current_response from profiles where id=%s for update", (name,)).fetchone()
        if not row:
            raise ValueError("Test profile unavailable.")
        fn(db, name, *row, data)
        result = jsonify({**state(db, name), "isTest": True})
        result.headers["Cache-Control"] = "no-store"
        return result


def enable(app):
    with psycopg.connect(database_url(), connect_timeout=5) as db:
        seed(db)
    app.config["PREVIEW_HANDLER"] = dispatch
    app.config["PREVIEW_PROFILES"] = [
        dict(name=name, family=family, notes=notes) for name, (family, notes, _) in PROFILES.items()
    ]
