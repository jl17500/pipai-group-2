# pipai-group-2

Smell Optimizer app for PiPAI Fall 2026, Group 2: a Flask backend on Railway Postgres and a
React page. The model is built in a separate repo,
[pgue25/scent-models](https://github.com/pgue25/scent-models) (v2; v1 came from jl17500/smell-model).

## Run locally

Terminal 1, the backend:

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
echo 'DATABASE_URL=<public Railway Postgres URL>' > .env   # never commit .env
.venv/bin/python load_schema.py   # creates and fills scent_ratings (safe to re-run)
.venv/bin/python app.py           # http://localhost:8000
```

Terminal 2, the frontend:

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to the Flask app on port 8000.

| file | what it does |
|---|---|
| `app.py` | Flask backend: serves the built page, `GET /api/recommend` and `POST /api/ratings` |
| `model/` | the fitted v2 model (`survey_model.py`) and its decision rule (`recommender.py`), copied from scent-models (see `model/INTEGRATION.md`); do not edit |
| `frontend/` | the React + Vite page: welcome, the Find Your Scent survey one step at a time, then the person's top scent family and 5 products, best match first; for each, "Have you smelled this?" Yes → rate 1-5 stars, No → swap it for another (with "Show me 5 more") |
| `ratings_schema.sql` | `survey_responses` and `product_ratings`, where the app saves survey answers and star ratings; `app.py` creates them on the first save. The model repo's `export/retrain.py` retrains on them by hand |
| `schema.sql`, `load_schema.py`, `scent_ratings.csv` | the original `scent_ratings` table and its data (no longer shown on the page) |
| `Dockerfile` | two-stage Railway build: Node builds `frontend/`, then the Python image copies `frontend/dist` and gunicorn serves it on `0.0.0.0:$PORT`; set `DATABASE_URL` to `${{Postgres.DATABASE_URL}}` in the app service's Variables |
