"""Smell Optimizer backend (Flask).

    python app.py        # http://localhost:8000 (or $PORT)

GET /             the one page (the built React app in frontend/dist)
GET /api/sample   three rows of scent_ratings, for the page's sample table
GET /api/recommend?gender=...&scent_clean_linen=1..4&...   survey answers -> top family + ranked products
                  (optional limit=5, category=perfume|candle); see model/INTEGRATION.md
"""
import os

import psycopg
from flask import Flask, jsonify, request, send_from_directory
from psycopg.rows import dict_row

from load_schema import database_url
from model.recommender import recommend
from model.survey_model import ABOUT_YOU, GRIDS

DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "dist")

# The survey's query keys (model/INTEGRATION.md, section 3): 4 about-you answers, 12 ranks 1-4.
RANK_KEYS = [f"{grid}_{option}" for grid, options in GRIDS.items() for option in options]
SURVEY_KEYS = list(ABOUT_YOU) + RANK_KEYS

app = Flask(__name__, static_folder=DIST, static_url_path="")


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/sample")
def sample():
    try:
        with psycopg.connect(database_url()) as conn, conn.cursor(row_factory=dict_row) as cur:
            # scent_ratings on Railway is a view with no id column, so sort by the shown columns.
            cur.execute("""
                SELECT person, item_label, rating_label
                FROM scent_ratings
                ORDER BY person, item_label, rating_label
                LIMIT 3
            """)
            return jsonify(cur.fetchall())
    except (Exception, SystemExit) as exc:  # database_url() exits when DATABASE_URL is missing
        return jsonify({"error": f"could not read scent_ratings: {exc}"}), 500


@app.get("/api/recommend")
def recommendation():
    unknown = sorted(set(request.args).difference(SURVEY_KEYS, {"limit", "category"}))
    missing = sorted(set(SURVEY_KEYS) - set(request.args))
    if unknown or missing:
        return jsonify({"error": "answer every survey question", "unknown": unknown, "missing": missing}), 400
    limit = request.args.get("limit", "3")
    if limit not in {"3", "5"}:
        return jsonify({"error": "limit must be 3 or 5"}), 400
    category = request.args.get("category") or None
    if category not in {None, "perfume", "candle"}:
        return jsonify({"error": "category must be perfume or candle"}), 400
    answers = {key: request.args[key].strip() for key in ABOUT_YOU}
    for key in RANK_KEYS:
        value = request.args[key].strip()
        if value not in {"1", "2", "3", "4"}:
            return jsonify({"error": f"{key} must be a rank from 1 to 4"}), 400
        answers[key] = int(value)
    try:
        result = recommend(answers, top_n=int(limit), category=category)
    except ValueError as exc:  # an about-you answer not on the form, or a grid with a repeated rank
        return jsonify({"error": str(exc)}), 400
    return jsonify({"data": "synthetic", "top_family": result["top_family"], "products": result["products"]})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
