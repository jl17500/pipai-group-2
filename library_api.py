"""Session-owned guest libraries, accounts, and the quiz feedback loop."""
from functools import wraps
import gzip
from hashlib import sha256
from pathlib import Path
import re
import json
import secrets
import uuid

import psycopg
from flask import current_app, Blueprint, Response, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from load_schema import database_url
from model.recommender import PRODUCTS, recommend, top_family
from model.survey_model import ABOUT_YOU, FAMILIES, GRIDS, VERSION, check_answers, person_features, predict_rating

api = Blueprint("library", __name__, url_prefix="/api")
KEYS = list(ABOUT_YOU) + [f"{g}_{o}" for g, opts in GRIDS.items() for o in opts]
COOKIE = "scent_session"
# v2 has only 143 distinct category/family mixtures. Score each once per profile.
def mix_key(category, shares):
    return category + ":" + ",".join(format(n, "g") for n in shares)


MIXES = {mix_key(cat, shares): (cat, dict(zip(FAMILIES, shares)))
         for _, _, cat, _, _, *shares, _ in PRODUCTS}
CATALOG = [
    dict(id=pid, name=name, category=cat, notes=tags.split(";"), mix=mix_key(cat, shares),
         family=FAMILIES[shares.index(max(shares))])
    for pid, name, cat, _, tags, *shares, _ in PRODUCTS
] + json.loads(Path(__file__).with_name("care.json").read_text())
LISTINGS = json.loads(Path(__file__).with_name("listings.json").read_text())
OFFERS = json.loads(Path(__file__).with_name("offers.json").read_text())
for item in CATALOG:
    if item["id"] in OFFERS:
        item["offers"] = OFFERS[item["id"]]
    if item["id"] in LISTINGS:
        # Keep the model's ranking statistic separate from the published Amazon rating.
        item["store"], item["photo"], average, count = LISTINGS[item["id"]]
        if average and count:
            item.update(average=average, reviewCount=count)
CATEGORIES = {p["id"]: p["category"] for p in CATALOG}
CATALOG_BYTES = json.dumps(CATALOG, separators=(",", ":")).encode()
COMPRESSED_CATALOG = gzip.compress(CATALOG_BYTES)


@api.get("/catalog")
def catalog():
    compressed = request.accept_encodings["gzip"] > 0
    response = Response(COMPRESSED_CATALOG if compressed else CATALOG_BYTES, mimetype="application/json")
    if compressed:
        response.headers["Content-Encoding"] = "gzip"
    response.vary.add("Accept-Encoding")
    response.cache_control.max_age = 0
    response.set_etag(sha256(response.data).hexdigest())
    response.make_conditional(request)
    return response


def valid_stars(value):
    return type(value) in (float, int) and 0.5 <= value <= 5 and value * 2 == int(value * 2)


def digest(token):
    return sha256(token.encode()).hexdigest()


def state(db, uid):
    username, rid, sharing = db.execute("select username, current_response, sharing from profiles where id=%s", (uid,)).fetchone()
    saved = db.execute("select product_id from shelf where profile_id=%s and saved_at is not null "
                       "order by saved_at desc", (uid,)).fetchall()
    rated = db.execute("select product_id, stars, rated_at from shelf where profile_id=%s "
                       "and stars is not null order by rated_at desc", (uid,))
    result = dict(username=username, sharing=sharing, saved=[r[0] for r in saved],
                  ratings=[dict(id=p, stars=s, date=d.isoformat()) for p, s, d in rated])
    result["purchases"] = dict(db.execute(
        "select product_id, verdict from purchase_feedback where profile_id=%s order by marked_at desc",
        (uid,)).fetchall())
    if rid:
        answers = answers_for(db, rid)
        result["family"] = top_family(answers)
        person = person_features(answers)
        result["estimates"] = {
            key: round(min(max(predict_rating(person, category, shares), 1.0), 5.0), 2)
            for key, (category, shares) in MIXES.items()
        }
        rows = db.execute("""select product_id, wildcard, predicted_rating from suggestions
                             where response_id=%s and state='current' order by shown_rank""", (rid,))
        result["matches"] = [dict(id=p, wildcard=w, predicted=pred) for p, w, pred in rows]
    if current_app.config.get("PREVIEW_PROFILES"):
        result["testProfiles"] = current_app.config["PREVIEW_PROFILES"]
    if username:
        result["friends"] = friends(db, uid)
    return result


def answers_for(db, rid):
    row = db.execute(f"select {', '.join(KEYS)} from survey_responses where id=%s", (rid,)).fetchone()
    return dict(zip(KEYS, row))


_ready = False


def ensure_tables(db):
    global _ready
    if not _ready:
        # Serialize idempotent migrations across gunicorn workers before any user transaction.
        with db.transaction():
            db.execute("select pg_advisory_xact_lock(181026)")
            db.execute(Path(__file__).with_name("ratings_schema.sql").read_text())
        _ready = True


def with_library(fn):
    """Serialize writes per profile. Only a random, expiring bearer cookie leaves the server."""
    @wraps(fn)
    def wrapped():
        data = request.get_json(silent=True) if request.method == "POST" else {}
        if not isinstance(data, dict) or request.headers.get("Sec-Fetch-Site") == "cross-site":
            return jsonify(error="Invalid request."), 400
        old = digest(request.cookies.get(COOKIE, ""))
        try:
            if "X-Test-Profile" in request.headers:
                handler = current_app.config.get("PREVIEW_HANDLER")
                if not handler:
                    return jsonify(error="Test profiles are disabled."), 403
                return handler(fn, request.headers["X-Test-Profile"], data)
            with psycopg.connect(database_url(), connect_timeout=5) as db:
                ensure_tables(db)
                found = db.execute("""select p.id, p.username, p.current_response from profiles p
                    join profile_sessions s on p.id=s.profile_id where s.token_hash=%s
                    and s.expires>now() for update of p""", (old,)).fetchone()
                if not found and fn.__name__ not in ("profile", "login", "logout"):
                    return jsonify(error="Session expired. Reload the page to continue."), 401
                uid, username, rid = found or (None, None, None)
                if not found and fn.__name__ == "profile":
                    uid = uuid.uuid4().hex
                    db.execute("insert into profiles (id) values (%s)", (uid,))
                current = fn(db, uid, username, rid, data)
                result = jsonify(state(db, current) if current else {})
                result.headers["Cache-Control"] = "no-store"
                if not found or fn.__name__ in ("register", "login", "logout"):
                    db.execute("delete from profile_sessions where token_hash=%s or expires<=now()", (old,))
                    if current:
                        token = secrets.token_urlsafe(32)
                        db.execute("insert into profile_sessions values (%s,%s,now()+interval '30 days')",
                                   (digest(token), current))
                        result.set_cookie(COOKIE, token, max_age=30*86400, httponly=True, samesite="Lax",
                                          secure=request.is_secure or request.headers.get("X-Forwarded-Proto") == "https")
                    else:
                        result.delete_cookie(COOKIE)
                return result
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except psycopg.errors.UniqueViolation:
            return jsonify(error="That username is taken. Try another."), 409
        except (psycopg.Error, SystemExit):
            return jsonify(error="Your library is unavailable. Please try again."), 503
    return wrapped


@api.get("/profile")
@with_library
def profile(db, uid, username, rid, data):
    return uid


def credentials(data):
    name, password = data.get("username"), data.get("password")
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{3,32}", name):
        raise ValueError("Use 3–32 letters, numbers, underscores or dashes for your username.")
    if not isinstance(password, str) or not 10 <= len(password) <= 128:
        raise ValueError("Use 10–128 characters for your password.")
    return name.lower(), password


@api.post("/register")
@with_library
def register(db, uid, username, rid, data):
    if username:
        raise ValueError("Sign out before creating another account.")
    name, password = credentials(data)
    db.execute("update profiles set username=%s, password_hash=%s where id=%s",
               (name, generate_password_hash(password), uid))
    return uid


@api.post("/login")
@with_library
def login(db, uid, username, rid, data):
    name, password = credentials(data)
    user = db.execute("select id, password_hash from profiles where username=%s", (name,)).fetchone()
    if not user or not check_password_hash(user[1], password):
        raise ValueError("Incorrect username or password.")
    return user[0]


@api.post("/logout")
@with_library
def logout(db, uid, username, rid, data):
    return None


def product(data):
    pid = data.get("id")
    if not isinstance(pid, str) or pid not in CATEGORIES:
        raise ValueError("Unknown product.")
    return pid


@api.post("/purchase")
@with_library
def purchase(db, uid, username, rid, data):
    pid = product(data)
    if "verdict" in data:
        verdict = data["verdict"]
        if verdict not in ("yes", "close", "miss", None):
            raise ValueError("Choose a match verdict.")
        if not db.execute("""update purchase_feedback set verdict=%s, answered_at=now()
                             where profile_id=%s and product_id=%s returning product_id""",
                          (verdict, uid, pid)).fetchone():
            raise ValueError("Mark the purchase first.")
    elif data.get("bought") is True:
        db.execute("insert into purchase_feedback (profile_id, product_id) values (%s, %s) on conflict do nothing",
                   (uid, pid))
    elif data.get("bought") is False:
        db.execute("delete from purchase_feedback where profile_id=%s and product_id=%s", (uid, pid))
    else:
        raise ValueError("Specify whether you bought this.")
    return uid


@api.post("/report")
@with_library
def report(db, uid, username, rid, data):
    pid = product(data)
    reason, note = data.get("reason"), data.get("note", "")
    if reason not in ("photo", "details", "duplicate", "link"):
        raise ValueError("Choose a product issue.")
    if not isinstance(note, str) or len(note) > 240 or "\x00" in note:
        raise ValueError("Use up to 240 characters for the description.")
    db.execute("""insert into catalog_reports (profile_id, product_id, reason, note)
                  values (%s, %s, %s, %s)
                  on conflict (profile_id, product_id, reason) do update
                  set note=excluded.note, reported_at=now(), resolved_at=null""",
               (uid, pid, reason, note.strip()))
    return uid


@api.post("/bookmark")
@with_library
def bookmark(db, uid, username, rid, data):
    pid = product(data)
    if type(data.get("saved")) is not bool:
        raise ValueError("Specify whether to save this product.")
    db.execute("""insert into shelf (profile_id,product_id,saved_at)
                  values (%s,%s,case when %s then now() end)
                  on conflict (profile_id,product_id) do update set saved_at=excluded.saved_at""",
               (uid, pid, data["saved"]))
    return uid


@api.post("/rate")
@with_library
def rate(db, uid, username, rid, data):
    pid = product(data)
    stars = data.get("stars")
    if "stars" not in data or (stars is not None and not valid_stars(stars)):
        raise ValueError("Choose a rating from 0.5 to 5 stars in half-star steps.")
    # An edit stays tied to the original exposure, even after taking another quiz.
    previous = db.execute("select response_id from shelf where profile_id=%s and product_id=%s and stars is not null",
                          (uid, pid)).fetchone()
    if previous:
        rid = previous[0]
    elif rid and not db.execute("select 1 from suggestions where response_id=%s and product_id=%s",
                                (rid, pid)).fetchone():
        rid = None  # A self-selected rating is not a model recommendation.
    db.execute("""insert into shelf (profile_id,product_id,stars,rated_at,response_id) values (%s,%s,%s,now(),%s)
                  on conflict (profile_id,product_id) do update set stars=excluded.stars,
                  rated_at=now(), response_id=excluded.response_id""", (uid, pid, stars, rid))
    if rid and stars is not None:
        db.execute("""insert into product_ratings
            (response_id,product_id,category,stars,smelled,shown_rank,wildcard,predicted_rating,model_version)
            select response_id,product_id,%s,%s,true,shown_rank,wildcard,predicted_rating,model_version
            from suggestions where response_id=%s and product_id=%s
            on conflict (response_id,product_id) do update set stars=excluded.stars""",
                   (CATEGORIES[pid], stars, rid, pid))
    elif rid:
        db.execute("delete from product_ratings where response_id=%s and product_id=%s", (rid, pid))
    return uid


@api.post("/matches")
@with_library
def matches(db, uid, username, rid, data):
    return create_matches(db, uid, rid, data)


def create_matches(db, uid, rid, data):
    swap = None
    if "answers" in data:
        answers = data["answers"]
        if not isinstance(answers, dict) or set(answers) != set(KEYS) or any(
                type(answers[k]) is not (str if k in ABOUT_YOU else int) for k in KEYS):
            raise ValueError("Please complete the quiz.")
        check_answers(answers)
        cols = ["visitor_id", *KEYS]
        rid = db.execute(f"insert into survey_responses ({', '.join(cols)}) values "
                         f"({', '.join(['%s']*len(cols))}) returning id",
                         [uid, *(answers[k] for k in KEYS)]).fetchone()[0]
        db.execute("update profiles set current_response=%s where id=%s", (rid, uid))
    elif rid:
        answers = answers_for(db, rid)
        if "swap" in data:
            pid = product({"id": data["swap"]})
            swap = db.execute("""update suggestions set state='swapped' where response_id=%s
                                 and product_id=%s and state='current' returning shown_rank,wildcard""",
                              (rid, pid)).fetchone()
            if not swap:
                raise ValueError("Refresh your matches and try again.")
    else:
        raise ValueError("Take the quiz first.")
    seen = db.execute("""select product_id from suggestions where response_id=%s
                         union select product_id from shelf where profile_id=%s and stars is not null""", (rid, uid))
    picks = recommend(answers, top_n=1 if swap else 5, wildcard=swap[1] if swap else True,
                      category=CATEGORIES[pid] if swap and not swap[1] else None,
                      exclude=[r[0] for r in seen])["products"]
    if not picks:
        raise ValueError("No more matches to show. Try exploring the catalog.")
    last_rank = db.execute("""select coalesce(max(shown_rank),0) from suggestions
                              where response_id=%s and state='current'""", (rid,)).fetchone()[0]
    for i, pick in enumerate(picks, last_rank + 1):
        db.execute("""insert into suggestions
                   (response_id, product_id, shown_rank, wildcard, predicted_rating, model_version)
                   values (%s,%s,%s,%s,%s,%s)""",
                   (rid, pick["product_id"], swap[0] if swap else i, pick["wildcard"], pick["predicted_rating"], VERSION))
    return uid


def friends(db, uid):
    # No saved items, quiz history, contact details or internal IDs are shared.
    rows = db.execute("""
        select p.username, r.product_id, r.stars, r.rated_at from follows f
        join profiles p on p.id=f.followed and p.sharing
        left join lateral (select product_id, stars, rated_at from shelf where profile_id=p.id
                           and stars is not null order by rated_at desc limit 50) r on true
        where f.follower=%s order by p.username,r.rated_at desc""", (uid,))
    users = {}
    for name, pid, stars, when in rows:
        ratings = users.setdefault(name, [])
        if pid:
            ratings.append(dict(id=pid, stars=stars, date=when.isoformat()))
    return users


@api.post("/sharing")
@with_library
def sharing(db, uid, username, rid, data):
    if not username or type(data.get("public")) is not bool:
        raise ValueError("Sign in to share your ratings.")
    db.execute("update profiles set sharing=%s where id=%s", (data["public"], uid))
    if not data["public"]:
        db.execute("delete from follows where followed=%s", (uid,))
    return uid


@api.post("/follow")
@with_library
def follow(db, uid, username, rid, data):
    name = str(data.get("username", "")).strip().lower()
    if not username or type(data.get("follow")) is not bool or name == username:
        raise ValueError("Enter a friend’s username.")
    user = db.execute("select id from profiles where username=%s and sharing", (name,)).fetchone()
    if not user:
        raise ValueError("No public profile found. Check the name or ask them to turn on sharing.")
    if data["follow"]:
        db.execute("insert into follows values (%s,%s) on conflict do nothing", (uid, user[0]))
    else:
        db.execute("delete from follows where follower=%s and followed=%s", (uid, user[0]))
    return uid
