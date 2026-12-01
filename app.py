"""Smell Optimizer backend (Flask).

    python app.py        # http://localhost:8000 (or $PORT)

GET /             the one page (the built React app in frontend/dist)
GET /api/sample   three rows of scent_ratings, for the page's sample table
GET /api/recommend?roses=1..6&...   quiz answers -> persona + ranked products (optional limit=5)
"""
import os

import psycopg
from flask import Flask, jsonify, request, send_from_directory
from psycopg.rows import dict_row

from load_schema import database_url
from model.recommender import recommend

DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "dist")

# Short query keys for the model's 9 quiz questions (model/INTEGRATION.md, section 5).
QUIZ_KEYS = {
    "roses": "Fresh roses",
    "evergreen": "Christmas tree (Evergreen)",
    "rain": "Air outside after summer rain",
    "cinnamon_rolls": "Freshly baked cinnamon rolls",
    "vanilla": "Vanilla candle",
    "ginger": "Freshly sliced ginger",
    "peaches": "Fresh peaches",
    "laundry": "Clean laundry",
    "orange_peel": "Orange peel",
}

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
    unknown = sorted(set(request.args).difference(QUIZ_KEYS, {"limit"}))
    missing = sorted(set(QUIZ_KEYS) - set(request.args))
    if unknown or missing:
        return jsonify({"error": "answer each of the 9 questions with 1-6",
                        "unknown": unknown, "missing": missing}), 400
    limit = request.args.get("limit", "3")
    if limit not in {"3", "5"}:
        return jsonify({"error": "limit must be 3 or 5"}), 400
    answers = {}
    for key, question in QUIZ_KEYS.items():
        value = request.args[key].strip()
        if value not in {"1", "2", "3", "4", "5", "6"}:
            return jsonify({"error": f"{key} must be a whole number from 1 to 6"}), 400
        answers[question] = int(value)
    result = recommend(answers, top_n=int(limit))
    return jsonify({"data": "synthetic", "persona": result["persona"], "products": result["products"]})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
