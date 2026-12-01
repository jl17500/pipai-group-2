"""Smell Optimizer backend (Flask).

    python app.py        # http://localhost:8000 (or $PORT)

GET /             the one page (static/index.html)
GET /api/sample   three rows of scent_ratings, for the page's sample table
"""
import os

import psycopg
from flask import Flask, jsonify, send_from_directory
from psycopg.rows import dict_row

from load_schema import database_url

app = Flask(__name__, static_folder="static")


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/sample")
def sample():
    try:
        with psycopg.connect(database_url()) as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute("select person, item_label, rating_label from scent_ratings order by id limit 3")
            return jsonify(cur.fetchall())
    except (Exception, SystemExit) as exc:  # database_url() exits when DATABASE_URL is missing
        return jsonify({"error": f"could not read scent_ratings: {exc}"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
