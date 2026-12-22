"""Scentbook backend (Flask).

    python app.py        # http://localhost:5050 (or $PORT)

GET /             the one page (the built React app in frontend/dist)
GET  /api/recommend?gender=...&scent_clean_linen=1..4&...   survey answers -> top family + ranked
                  products (optional limit=1|3|5, category=perfume|candle, exclude=ASIN,ASIN,
                  wildcard=1); see model/INTEGRATION.md
POST /api/ratings  save a person's survey answers and star ratings (db/ratings_schema.sql)
"""
import os
import re

from flask import Flask, jsonify, request, send_from_directory

from backend.security import connect, install
from backend.library_api import api, valid_stars, with_library
from model.recommender import PRODUCTS, recommend
from model.survey_model import ABOUT_YOU, GRIDS, VERSION as MODEL_VERSION, check_answers

DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "dist")

# The survey's query keys (model/INTEGRATION.md, section 3): 4 about-you answers, 12 ranks 1-4.
RANK_KEYS = [f"{grid}_{option}" for grid, options in GRIDS.items() for option in options]
SURVEY_KEYS = list(ABOUT_YOU) + RANK_KEYS
PRODUCT_CATEGORY = {p[0]: p[2] for p in PRODUCTS}
app = Flask(__name__, static_folder=DIST, static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
app.config["FAVORITE_FOURTH"] = os.getenv("SCENTBOOK_FOURTH_PICK", "1") == "1"
app.config["RANKING_V3"] = os.getenv("SCENTBOOK_RANKING_V3") == "1"
app.register_blueprint(api)
install(app)
if os.getenv("SCENTBOOK_TEST_ACCOUNTS") == "1":
    from backend.preview_profiles import enable
    enable(app, create=False)  # run `python -m backend.maintenance test-accounts` first


@app.after_request
def cache_assets(response):
    # Only Vite's content-hashed filenames change with their contents.
    if (request.endpoint == "static" and response.status_code in (200, 304)
            and re.fullmatch(r"/assets/[^/]+-[A-Za-z0-9_-]{8}\.(js|css|woff2|webp)", request.path)):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


@app.get("/")
@app.get("/quiz", strict_slashes=False)
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/recommend")
@with_library
def recommendation(db, uid, username, rid, data):
    unknown = sorted(set(request.args).difference(SURVEY_KEYS, {"limit", "category", "exclude", "wildcard"}))
    missing = sorted(set(SURVEY_KEYS) - set(request.args))
    if unknown or missing:
        return jsonify({"error": "answer every survey question", "unknown": unknown, "missing": missing}), 400
    limit = request.args.get("limit", "3")
    if limit not in {"1", "3", "5"}:
        return jsonify({"error": "limit must be 1, 3 or 5"}), 400
    category = request.args.get("category") or None
    if category not in {None, "perfume", "candle"}:
        return jsonify({"error": "category must be perfume or candle"}), 400
    exclude = [pid for pid in request.args.get("exclude", "").split(",") if pid][:500]
    wildcard = request.args.get("wildcard", "0")
    if wildcard not in {"0", "1"}:
        return jsonify({"error": "wildcard must be 0 or 1"}), 400
    answers = {key: request.args[key].strip() for key in ABOUT_YOU}
    for key in RANK_KEYS:
        value = request.args[key].strip()
        if value not in {"1", "2", "3", "4"}:
            return jsonify({"error": f"{key} must be a rank from 1 to 4"}), 400
        answers[key] = int(value)
    try:
        result = recommend(answers, top_n=int(limit), category=category, exclude=exclude,
                           wildcard=wildcard == "1")
    except ValueError as exc:  # an about-you answer not on the form, or a grid with a repeated rank
        return jsonify({"error": str(exc)}), 400
    response = jsonify({"data": "synthetic", "top_family": result["top_family"], "products": result["products"]})
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/api/ratings")
def save_ratings():
    """Body: {"visitor_id": str, "response_id": int or null, "answers": {16 survey answers},
    "ratings": [{"product_id", "stars" 0.5-5, "smelled" bool, "shown_rank" int, "wildcard" bool,
    "predicted_rating" number}]}. Without response_id the answers are saved as a new response.
    Returns {"response_id": int, "saved": n}."""
    body = request.get_json(silent=True) or {}
    visitor_id = str(body.get("visitor_id") or "").strip()[:64]
    answers, ratings, response_id = body.get("answers") or {}, body.get("ratings") or [], body.get("response_id")
    if not visitor_id:
        return jsonify({"error": "visitor_id is required"}), 400
    try:
        answers = {k: (int(answers[k]) if k in RANK_KEYS else answers[k]) for k in SURVEY_KEYS}
        check_answers(answers)
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify({"error": f"answers: {exc}"}), 400
    if not isinstance(ratings, list) or not 1 <= len(ratings) <= 10:
        return jsonify({"error": "ratings must be a list of 1 to 10 items"}), 400
    rows = []
    for r in ratings:
        pid = str(r.get("product_id", ""))
        stars = r.get("stars")
        if pid not in PRODUCT_CATEGORY:
            return jsonify({"error": f"unknown product_id {pid}"}), 400
        if not valid_stars(stars):
            return jsonify({"error": "use half-star steps from 0.5 to 5"}), 400
        pred = r.get("predicted_rating")
        rows.append((pid, PRODUCT_CATEGORY[pid], stars, bool(r.get("smelled")), int(r.get("shown_rank") or 0),
                     bool(r.get("wildcard")), float(pred) if isinstance(pred, (int, float)) else None))
    try:
        with connect() as conn:
            if response_id is None:
                cols = ["visitor_id"] + SURVEY_KEYS
                response_id = conn.execute(
                    f"insert into survey_responses ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) returning id",
                    [visitor_id] + [answers[k] for k in SURVEY_KEYS]).fetchone()[0]
            else:
                owner = conn.execute("select visitor_id from survey_responses where id = %s", (response_id,)).fetchone()
                if not owner or owner[0] != visitor_id:
                    return jsonify({"error": "unknown response_id"}), 400
            with conn.cursor() as cur:
                cur.executemany(
                    """insert into product_ratings (response_id, product_id, category, stars, smelled, shown_rank,
                       wildcard, predicted_rating, model_version) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                       on conflict (response_id, product_id) do update set stars = excluded.stars,
                       smelled = excluded.smelled""",
                    [(response_id, *row, MODEL_VERSION) for row in rows])
        return jsonify({"response_id": response_id, "saved": len(rows)})
    except (Exception, SystemExit):  # database_url() exits when DATABASE_URL is missing
        return jsonify({"error": "could not save ratings"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5050")))
