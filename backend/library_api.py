"""Session-owned guest libraries, accounts, and the quiz feedback loop."""
from datetime import datetime, timezone
from functools import wraps
import gzip
import os
from hashlib import sha256
from pathlib import Path
import re
import json
import secrets
import uuid

import psycopg
from flask import g, current_app, Blueprint, Response, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from backend import pilot
from backend.security import connect, digest, erase
from model.recommender import PRODUCTS, top_family
from model.profile_matcher import PROFILE_POLICY, profile_prediction
from model.calibration import VERSION as CALIBRATION_VERSION, calibrated_prediction
from model.ensemble import VERSION as ENSEMBLE_VERSION, ensemble
from model.personalization import ADDITIONS, AMAZON_CARE, LABELS, Matcher, POLICY, care_mix, score_for
from model.cold_start import favorite_evidence, load_links, promotion_links, tie_scores
from model.survey_model import ABOUT_YOU, FAMILIES, GRIDS
from model.quiz_preferences import Preferences, check_style, from_storage, version as quiz_version
from psycopg.types.json import Jsonb

api = Blueprint("library", __name__, url_prefix="/api")
KEYS = list(ABOUT_YOU) + [f"{g}_{o}" for g, opts in GRIDS.items() for o in opts]
COOKIE = "scent_session"
# v2 has only 143 distinct category/family mixtures. Score each once per profile.
def mix_key(category, shares):
    return category + ":" + ",".join(format(n, "g") for n in shares)


MIXES = {mix_key(cat, shares): (cat, dict(zip(FAMILIES, shares)))
         for _, _, cat, _, _, *shares, _ in PRODUCTS}
CATALOG_DIR = Path(__file__).resolve().parents[1] / "catalog"
CATALOG = [
    dict(id=pid, name=name, category=cat, notes=tags.split(";"), mix=mix_key(cat, shares),
         family=FAMILIES[shares.index(max(shares))])
    for pid, name, cat, _, tags, *shares, _ in PRODUCTS
] + json.loads((CATALOG_DIR / "care.json").read_text(encoding="utf8"))
# Project editorial notes into the same four families as the original perfumes.
# Leave the generated model, source labels and image provenance out of the API.
for addition in ADDITIONS:
    product = {k: v for k, v in addition.items() if k not in ("audience", "imageSource")}
    if product["category"] == "perfume":
        weights = care_mix(product)
        product["mix"] = mix_key("perfume", [weights[f] for f in FAMILIES])
        MIXES.setdefault(product["mix"], ("perfume", weights))
    CATALOG.append(product)
CATALOG.extend(AMAZON_CARE)

LISTINGS = json.loads((CATALOG_DIR / "listings.json").read_text(encoding="utf8"))
OFFERS = json.loads((CATALOG_DIR / "offers.json").read_text(encoding="utf8"))
for item in CATALOG:
    if item["id"] in OFFERS:
        item["offers"] = OFFERS[item["id"]]
    if item["id"] in LISTINGS:
        # Keep the model's ranking statistic separate from the published Amazon rating.
        item["store"], item["photo"], average, count = LISTINGS[item["id"]]
        if average and count:
            item.update(average=average, reviewCount=count)
PREFERENCES = Preferences(CATALOG, LABELS)
CATEGORIES = {p["id"]: p["category"] for p in CATALOG}
if os.getenv("SCENTBOOK_QUIZ_CANDIDATE") == "1":
    from model.quiz_candidate import QuizCandidate
    MATCHER = QuizCandidate(CATALOG, MIXES)
    POLICY = "synthetic-quiz-1-" + sha256(json.dumps(MATCHER.weights, sort_keys=True).encode()).hexdigest()[:10]
elif os.getenv("SCENTBOOK_PROFILE_MODEL") == "1":
    from model.profile_matcher import ProfileMatcher
    MATCHER = ProfileMatcher(CATALOG, MIXES)
    POLICY = PROFILE_POLICY
else:
    MATCHER = Matcher(CATALOG, MIXES)
# Separate new recommendation batches in top_five_report without relabeling
# historical suggestions or changing the underlying prediction model.
RANKING_POLICY = POLICY + "+distinct-lines-1+catalog-3"
NOTE_LINKS = None
if note_source := os.getenv("SCENTBOOK_QUIZ_NOTES", "bundled"):
    NOTE_LINKS = load_links(note_source, CATALOG)
    RANKING_POLICY += "+cue-1-" + sha256(json.dumps(NOTE_LINKS, sort_keys=True).encode()).hexdigest()[:10]
PROMOTION_LINKS = promotion_links(NOTE_LINKS, CATALOG) if NOTE_LINKS else {}
CATALOG_BYTES = json.dumps(CATALOG, separators=(",", ":")).encode()
COMPRESSED_CATALOG = gzip.compress(CATALOG_BYTES, mtime=0)
CATALOG_ETAGS = {
    False: sha256(CATALOG_BYTES).hexdigest(),
    True: sha256(COMPRESSED_CATALOG).hexdigest(),
}


@api.get("/catalog")
def catalog():
    compressed = request.accept_encodings["gzip"] > 0
    response = Response(COMPRESSED_CATALOG if compressed else CATALOG_BYTES, mimetype="application/json")
    if compressed:
        response.headers["Content-Encoding"] = "gzip"
    response.vary.add("Accept-Encoding")
    response.cache_control.max_age = 0
    response.set_etag(CATALOG_ETAGS[compressed])
    response.make_conditional(request)
    return response


def valid_stars(value):
    return type(value) in (float, int) and 0.5 <= value <= 5 and value * 2 == int(value * 2)


def rating_history(db, uid, *, compare=False):
    # Fetch earlier pairs in the same query, keeping comparison data out of the client history.
    rows = db.execute("""
        select product_id, stars, rated_at, prior_prediction,
               case when %s and comparison is not null
                    and first_rated_at >= coalesce(p.comparison_since, '-infinity')
                    then comparison->'stars' end
        from shelf r join profiles p on p.id=r.profile_id
        where r.profile_id=%s and stars is not null
        order by rated_at desc, product_id""", (compare, uid))
    history, pairs = [], []
    for pid, stars, date, prior, first_stars in rows:
        prediction = round(prior, 2) if prior is not None else None
        history.append(dict(id=pid, stars=stars, date=date.isoformat(), firstPrediction=prediction))
        if first_stars is not None:
            pairs.append((first_stars, prediction))
    return history, pairs


def recent_ratings(db, uid):
    return rating_history(db, uid)[0]


def state(db, uid):
    username, rid, sharing, has_email, comparing, hidden = db.execute(
        """select username, current_response, sharing, email is not null,
                  coalesce(comparison_since <= now(), true), rating_prompt_hidden from profiles where id=%s""",
        (uid,)).fetchone()
    saved = db.execute("select product_id from shelf where profile_id=%s and saved_at is not null "
                       "order by saved_at desc", (uid,)).fetchall()
    ratings = recent_ratings(db, uid)
    result = dict(username=username, sharing=sharing, saved=[r[0] for r in saved], ratings=ratings)
    result["purchases"] = dict(db.execute(
        "select product_id, verdict from purchase_feedback where profile_id=%s order by marked_at desc",
        (uid,)).fetchall())
    if current_app.config.get("PREVIEW_PROFILES"):
        result["testProfiles"] = current_app.config["PREVIEW_PROFILES"]
    # Every library response passes through here, including ratings and reloads.
    # Guests can see their quiz summary. Keep product matches and forecasts locked.
    if not (username and has_email and rid):
        for rating in ratings:
            rating["firstPrediction"] = None
        result["resultsLocked"] = bool(rid)
        result["needsEmail"] = bool(username and not has_email)
        result["needsQuiz"] = bool(username and has_email and not rid)
        if rid:
            # A teaser built only from the person's own answers, so the sign-up
            # step can show what they earned. Products and forecasts stay locked.
            answers = answers_for(db, rid)
            result["preview"] = dict(families=profile_families(answers), firstChoices=first_choices(answers))
        return result

    result.update(comparePredictions=comparing, ratingPromptHidden=hidden)
    answers = answers_for(db, rid)
    scores = MATCHER.scores(answers, ratings)
    if scores[1]:
        result["personal"] = scores[1]
    prefs = answers.get("preferences", {})
    if prefs:
        result["preferences"] = prefs
        result["excludedIds"] = sorted(PREFERENCES.excluded(prefs))
    result["family"] = prefs.get("lean") or top_family(answers)
    result["families"] = profile_families(answers)
    result["firstChoices"] = first_choices(answers)
    result["estimates"] = scores[0]
    rows = db.execute("""select product_id, wildcard, state from suggestions
                         where response_id=%s order by shown_rank""", (rid,)).fetchall()
    result["swapped"] = [p for p, _, status in rows if status == "swapped"]
    # Keep the issued prediction immutable in SQL. Cards always show the
    # same current estimate as the product sheet, even after a rating edit.
    result["matches"] = [
        dict(id=p, wildcard=w, predicted=score_for(MATCHER.items[p], scores))
        for p, w, status in rows if status == "current" and p in MATCHER.items
    ]
    result["friends"] = friends(db, uid)
    return result


def save_quiz_result(db, uid, payload):
    """Freeze the initial unlocked API response, without claiming the user saw it."""
    matches = []
    for match in payload["matches"]:
        score = match["predicted"]
        # Same rounding as Math.round(score * 20) on the result cards.
        matches.append(dict(match, percent=int(score * 20 + .5) if score is not None else None))
    result = dict(families=payload["families"], matches=matches)
    db.execute("""update survey_responses q set initial_result=%s
                  from profiles p where p.id=%s and q.id=p.current_response
                  and q.visitor_id=p.id and q.initial_result is null""", (Jsonb(result), uid))


def first_choices(answers):
    return [o for grid, options in GRIDS.items() for o in options if answers[f"{grid}_{o}"] == 1]


def profile_families(answers):
    """Show a runner-up only if it ranked in the top two on at least two grids."""
    ranks = {family: [answers[f"{grid}_{options[i]}"] for grid, options in GRIDS.items()]
             for i, family in enumerate(FAMILIES)}
    primary = answers.get("preferences", {}).get("lean") or top_family(answers)
    rest = [f for f in FAMILIES if f != primary and sum(v <= 2 for v in ranks[f]) >= 2]
    return [primary] + sorted(rest, key=lambda f: sum(ranks[f]))[:1]


def answers_for(db, rid):
    row = db.execute(f"select {', '.join(KEYS)}, preferences, perfume_style_override "
                     "from survey_responses where id=%s", (rid,)).fetchone()
    *submitted, override = row
    answers = from_storage(submitted)
    if override is not None:
        answers["preferences"]["perfumeStyle"] = override
    return answers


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
            with connect() as db:
                found = db.execute("""select p.id, p.username, p.current_response, p.email is not null,
                    coalesce(p.comparison_since <= now(), true) from profiles p
                    join profile_sessions s on p.id=s.profile_id where s.token_hash=%s
                    and s.expires>now() for update of p""", (old,)).fetchone()
                if not found and fn.__name__ not in ("profile", "enroll", "login", "logout"):
                    return jsonify(error="Session expired. Reload the page to continue."), 401
                uid, username, rid, has_email, comparing = found or (None, None, None, False, False)
                # Check the locked account even when another tab still shows an old preference.
                g.compare_ratings = bool(username and has_email and rid and comparing)
                needs_account = fn.__name__ in ("recommendation", "follow", "sharing", "feedback_settings") or (
                    fn.__name__ == "matches" and "answers" not in data)
                if needs_account and not (username and has_email and rid):
                    return jsonify(error="Sign in with email and finish the quiz first."), 403
                if not found and fn.__name__ in ("profile", "enroll"):
                    uid = uuid.uuid4().hex
                    db.execute("insert into profiles (id) values (%s)", (uid,))
                g.pilot_member, g.pilot_tag = pilot.active(db, uid) if uid else (None, None)
                current = fn(db, uid, username, rid, data)
                if isinstance(current, (Response, tuple)):
                    return current
                payload = state(db, current) if current else {}
                # Quiz-first guests unlock on registration or explicit import.
                # Never reconstruct historical scores on reload or ordinary login.
                unlocked = (fn.__name__ in ("register", "add_email")
                            or (fn.__name__ == "matches" and "answers" in data)
                            or (fn.__name__ == "login" and data.get("useQuiz") is True
                                and not username and rid))
                if unlocked and "matches" in payload:
                    save_quiz_result(db, current, payload)
                if current and (current != uid or fn.__name__ == "enroll"):
                    g.pilot_member, g.pilot_tag = pilot.active(db, current)
                if current and g.pilot_tag:
                    payload["pilotTag"] = g.pilot_tag
                result = jsonify(payload)
                result.headers["Cache-Control"] = "no-store"
                if not found or fn.__name__ in ("register", "login", "logout", "logout_all", "delete_account"):
                    db.execute("delete from profile_sessions where token_hash=%s", (old,))
                    if current:
                        token = secrets.token_urlsafe(32)
                        db.execute("insert into profile_sessions values (%s,%s,now()+interval '30 days')",
                                   (digest(token), current))
                        result.set_cookie(COOKIE, token, max_age=30*86400, httponly=True, samesite="Lax",
                                          secure=request.is_secure or current_app.config["PRODUCTION"])
                    else:
                        result.delete_cookie(COOKIE, secure=request.is_secure, httponly=True, samesite="Lax")
                return result
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except psycopg.errors.UniqueViolation:
            return jsonify(error="That email or username is taken. Sign in or try another."), 409
        except (psycopg.Error, SystemExit):
            return jsonify(error="Your library is unavailable. Please try again."), 503
    return wrapped


@api.get("/profile")
@with_library
def profile(db, uid, username, rid, data):
    return uid


@api.post("/pilot/join")
@with_library
def enroll(db, uid, username, rid, data):
    pilot.join(db, uid, data.get("code"))
    return uid


@api.post("/pilot/events")
@with_library
def record_events(db, uid, username, rid, data):
    pilot.ingest(db, data, rid, CATEGORIES)
    return Response(status=204)


def email_address(value):
    email = value.strip().lower() if isinstance(value, str) else ""
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", email):
        raise ValueError("Enter a valid email address.")
    return email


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
    email = email_address(data.get("email"))
    db.execute("update profiles set username=%s, email=%s, password_hash=%s where id=%s",
               (name, email, generate_password_hash(password), uid))
    return uid


@api.post("/login")
@with_library
def login(db, uid, username, rid, data):
    identifier = data.get("email") or data.get("username")
    if isinstance(identifier, str) and "@" in identifier:
        key, value = "email", email_address(identifier)
    else:
        key, value = "username", credentials(data)[0]
    user = db.execute(f"select id, password_hash from profiles where {key}=%s for update", (value,)).fetchone()
    password = data.get("password")
    if not user or not isinstance(password, str) or len(password) > 128 or not check_password_hash(user[1], password):
        raise ValueError("Incorrect email, username or password.")
    # Apply a guest quiz only when explicitly requested from the results screen.
    if data.get("useQuiz") is True and not username and rid:
        answers = answers_for(db, rid)
        if "preferences" in answers:
            for k in ABOUT_YOU:
                answers.pop(k)
        g.pilot_member, g.pilot_tag = pilot.active(db, user[0])
        create_matches(db, user[0], None, {"answers": answers})
    return user[0]


@api.post("/email")
@with_library
def add_email(db, uid, username, rid, data):
    email = email_address(data.get("email"))
    if not username or not db.execute(
            "update profiles set email=%s where id=%s and email is null returning id", (email, uid)).fetchone():
        raise ValueError("Sign in to an account that needs an email.")
    return uid


@api.post("/logout-all")
@with_library
def logout_all(db, uid, username, rid, data):
    db.execute("delete from profile_sessions where profile_id=%s", (uid,))


@api.post("/delete-account")
@with_library
def delete_account(db, uid, username, rid, data):
    password = data.get("password")
    stored = db.execute("select password_hash from profiles where id=%s", (uid,)).fetchone()[0]
    if not stored or not isinstance(password, str) or len(password) > 128 or not check_password_hash(stored, password):
        raise ValueError("Incorrect password.")
    erase(db, uid)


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
    if pilot.member():
        was_saved = db.execute("select 1 from shelf where profile_id=%s and product_id=%s and saved_at is not null",
                               (uid, pid)).fetchone()
        if bool(was_saved) != data["saved"]:
            pilot.event(db, "save" if data["saved"] else "unsave", rid, pid, CATEGORIES[pid])
    db.execute("""insert into shelf (profile_id,product_id,saved_at)
                  values (%s,%s,case when %s then now() end)
                  on conflict (profile_id,product_id) do update set saved_at=excluded.saved_at""",
               (uid, pid, data["saved"]))
    return uid


@api.post("/feedback-settings")
@with_library
def feedback_settings(db, uid, username, rid, data):
    if set(data) == {"hidePrompt"} and type(data["hidePrompt"]) is bool:
        db.execute("update profiles set rating_prompt_hidden=%s where id=%s", (data["hidePrompt"], uid))
    elif set(data) == {"compare"} and type(data["compare"]) is bool:
        if data["compare"]:
            db.execute("update profiles set comparison_since=now() where id=%s and comparison_since > now()", (uid,))
        else:
            # No start date means the default. Infinity excludes every future rating until re-enabled.
            db.execute("update profiles set comparison_since='infinity' where id=%s", (uid,))
            db.execute("update shelf set comparison=null where profile_id=%s and comparison is not null", (uid,))
    else:
        raise ValueError("Choose a rating preference.")
    return uid


def compare_forecasts(item, answers, history, scores, data, calibration_pairs):
    """Only the old history is available here. Never accept a forecast from the browser."""
    predictor, version = pilot.experiment()
    candidate = predictor.scores(answers, history, target=item["id"])
    source = data.get("source")

    # A missing visibility signal is unknown. A missing public score has no substitute.
    def observed(key):
        value = data.get(key)
        return value if type(value) is bool else None

    predictions = dict(live=score_for(item, scores), quiz_only=score_for(item, (scores[0], {})),
                       candidate=score_for(item, candidate), popularity=item.get("average"),
                       no_amazon=profile_prediction(item, MATCHER.items, scores[0], history))
    combined, count = ensemble(predictions)
    # The live estimate already has its own column on the same shelf row.
    live = predictions.pop("live")
    try:
        calibrated, pairs = calibrated_prediction(live, calibration_pairs)
    except Exception:
        # Record a missing forecast without discarding the other six.
        current_app.logger.exception("Skipped personal calibration")
        calibrated = pairs = None
    return dict(predictions, ensemble=combined, ensemble_count=count, ensemble_version=ENSEMBLE_VERSION,
                calibrated=calibrated, calibrated_count=pairs, calibrated_version=CALIBRATION_VERSION,
                no_amazon_version=PROFILE_POLICY, popularity_version="public-average-1",
                category=item["category"], review_count=item.get("reviewCount"),
                match_seen=observed("seen"), reviews_seen=observed("reviewsSeen"),
                candidate_version=version, prior_count=len(history),
                source=source if source in ("log", "detail") else "unknown")


@api.post("/rate")
@with_library
def rate(db, uid, username, rid, data):
    pid = product(data)
    stars = data.get("stars")
    if "stars" not in data or (stars is not None and not valid_stars(stars)):
        raise ValueError("Choose a rating from 0.5 to 5 stars in half-star steps.")
    # An edit stays tied to the original exposure, even after taking another quiz.
    previous = db.execute("""select response_id, first_rated_at, prior_prediction, prediction_version, prediction_response_id, stars
                             from shelf where profile_id=%s and product_id=%s
                               and (stars is not null or rated_at is not null)""", (uid, pid)).fetchone()
    first = prediction = version = context = comparison = None
    if previous and previous[-1] is not None:
        if previous[-1] != stars:
            pilot.event(db, "remove" if stars is None else "edit", rid, pid, CATEGORIES[pid])
        rid, first, prediction, version, context, _ = previous
    elif stars is not None:
        # Snapshot the server estimate before accepting the label. This is
        # distinct from the original quiz suggestion and does not imply a view.
        first = datetime.now(timezone.utc)
        answers = answers_for(db, rid) if rid else None
        compare = not previous and not pilot.member() and getattr(g, "compare_ratings", False)
        history, pairs = rating_history(db, uid, compare=compare)
        scores = MATCHER.scores(answers, history)
        version = POLICY + quiz_version(answers)
        if pilot.member():
            is_first = pilot.first_rating(db, MATCHER.items[pid], answers, history, rid, scores, version, stars, data)
            pilot.event(db, "rate" if is_first else "rerate", rid, pid, CATEGORIES[pid])
        item = MATCHER.items[pid]
        prediction = score_for(item, scores)
        # Cleared ratings retain rated_at. Re-adding one cannot create another first rating.
        if compare and prediction is not None:
            try:
                forecasts = compare_forecasts(item, answers, history, scores, data, pairs)
                comparison = Jsonb(dict(forecasts, stars=stars))
            except Exception:
                # An unavailable experimental predictor must never block saving a rating.
                current_app.logger.exception("Skipped model comparison")
        context = rid
        if rid and not db.execute("select 1 from suggestions where response_id=%s and product_id=%s",
                                  (rid, pid)).fetchone():
            rid = None
    if stars is None:
        first = prediction = version = context = None
    db.execute("""insert into shelf (profile_id,product_id,stars,rated_at,response_id,
                                    first_rated_at,prior_prediction,prediction_version,prediction_response_id,comparison)
                  values (%s,%s,%s,clock_timestamp(),%s,%s,%s,%s,%s,%s)
                  on conflict (profile_id,product_id) do update set stars=excluded.stars,
                  rated_at=excluded.rated_at, response_id=excluded.response_id,
                  first_rated_at=excluded.first_rated_at, prior_prediction=excluded.prior_prediction,
                  prediction_version=excluded.prediction_version,
                  prediction_response_id=excluded.prediction_response_id,
                  comparison=case when excluded.stars is null then null
                                  else coalesce(shelf.comparison,excluded.comparison) end""",
               (uid, pid, stars, rid if stars is not None else None, first, prediction, version, context, comparison))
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


def change_perfume_style(db, rid, answers, style):
    """Keep matching cards in place and return the ranks that need new perfumes."""
    if "preferences" not in answers:
        raise ValueError("Take the scent-first quiz to choose a perfume style.")
    answers["preferences"]["perfumeStyle"] = check_style(style)
    db.execute("update survey_responses set perfume_style_override=%s where id=%s", (style, rid))
    # Keep the exposure history. A filter change is not a swap or a new quiz.
    blocked = PREFERENCES.style_exclusions.get(style, ())
    rows = db.execute("""update suggestions set state='previous' where response_id=%s
                         and state='current' and product_id=any(%s) returning shown_rank""",
                      (rid, list(blocked)))
    return sorted(rank for rank, in rows)


def create_matches(db, uid, rid, data):
    swap = None
    slots = None
    if "perfumeStyle" in data and len(data) != 1:
        raise ValueError("Change the perfume style separately.")
    if "answers" in data:
        raw = data["answers"]
        answers = PREFERENCES.parse(raw)
        cols = ["visitor_id", *KEYS, "preferences"]
        prefs = answers.get("preferences")
        # Store only explicit choices. Never write scoring defaults to demographic columns.
        submitted = {**raw, **raw.get("demographics", {})}
        rid = db.execute(f"insert into survey_responses ({', '.join(cols)}) values "
                         f"({', '.join(['%s']*len(cols))}) returning id",
                         [uid, *(submitted.get(k) for k in KEYS), Jsonb(prefs) if prefs else None]).fetchone()[0]
        db.execute("update profiles set current_response=%s where id=%s", (rid, uid))
        pilot.event(db, "quiz_complete", rid)
    elif rid:
        answers = answers_for(db, rid)
        if "perfumeStyle" in data:
            slots = change_perfume_style(db, rid, answers, data["perfumeStyle"])
            if not slots:
                return uid
        elif "swap" in data:
            pid = product({"id": data["swap"]})
            swap = db.execute("""update suggestions set state='swapped' where response_id=%s
                                 and product_id=%s and state='current' returning shown_rank,wildcard""",
                              (rid, pid)).fetchone()
            if not swap:
                raise ValueError("Refresh your matches and try again.")
            pilot.event(db, "swap", rid, pid, CATEGORIES[pid])
    else:
        raise ValueError("Take the quiz first.")
    ratings = recent_ratings(db, uid)
    seen = {r["id"] for r in ratings}
    seen.update(r[0] for r in db.execute("select product_id from suggestions where response_id=%s", (rid,)))
    scores = MATCHER.scores(answers, ratings)
    note_ties = tie_scores(NOTE_LINKS, answers) if NOTE_LINKS is not None else None
    favorites = None
    prefs = answers.get("preferences", {})
    constraints = dict(blocked=PREFERENCES.excluded(prefs),
                       priority=PREFERENCES.priority(prefs))
    family = prefs.get("lean") or top_family(answers)
    ranking_policy = RANKING_POLICY + quiz_version(answers)
    if prefs.get("perfumeStyle", "any") != "any":
        ranking_policy += "+perfume-" + prefs["perfumeStyle"]
    evidence = None
    if PROMOTION_LINKS and not swap and not slots:
        evidence = favorite_evidence(PROMOTION_LINKS, answers)
    lead = evidence if os.getenv("SCENTBOOK_LEAD", "1") == "1" else None
    if lead:
        ranking_policy += "+lead-1"
    if current_app.config.get("FAVORITE_FOURTH") and evidence:
        favorites = evidence
        ranking_policy += "+favorite-fourth-1"
    # Only full batches use V3. Swaps and perfume refills keep their original scope.
    if current_app.config.get("RANKING_V3") and not swap and not slots and type(MATCHER) is Matcher:
        constraints["v3_evidence"] = evidence or {}
        ranking_policy += "+ranking-v3"
    if slots:
        picks = MATCHER.rank(scores, family, answers["gender"], seen, **constraints,
                             count=len(slots), wildcard=False, category="perfume", note_ties=note_ties)
    else:
        picks = MATCHER.rank(scores, family, answers["gender"], seen, **constraints,
                             count=1 if swap else 5, wildcard=swap[1] if swap else True,
                             category=CATEGORIES[pid] if swap and not swap[1] else None,
                             note_ties=note_ties, favorites=favorites, lead_evidence=lead)
    if swap and not picks:
        # Small categories can run out. Refill the slot without repeating a product.
        picks = MATCHER.rank(scores, family, answers["gender"], seen, **constraints,
                             count=1, wildcard=swap[1], note_ties=note_ties)
    if not picks and not slots:
        raise ValueError("No more matches to show. Try exploring the catalog.")
    if swap:
        slots = [swap[0]]
    elif not slots:
        last_rank = db.execute("""select coalesce(max(shown_rank),0) from suggestions
                                  where response_id=%s and state='current'""", (rid,)).fetchone()[0]
        slots = range(last_rank + 1, last_rank + 1 + len(picks))
    # A narrow filter can exhaust available perfume lines. Never relax the filter.
    for rank, pick in zip(slots, picks):
        db.execute("""insert into suggestions
                   (response_id, product_id, shown_rank, wildcard, predicted_rating, model_version)
                   values (%s,%s,%s,%s,%s,%s)""",
                   (rid, pick["product_id"], rank, pick["wildcard"], pick["predicted_rating"], ranking_policy))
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
