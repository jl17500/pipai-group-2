# pipai-group-2

Smell Optimizer app for PiPAI Fall 2026, Group 2: a Flask backend on Railway Postgres and a
React page. The model is built in a separate repo,
[jl17500/smell-model](https://github.com/jl17500/smell-model).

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
| `app.py` | Flask backend: serves the built page, `GET /api/sample` and `GET /api/recommend` |
| `model/` | the fitted v1 model and its decision rule, copied from smell-model (see `model/INTEGRATION.md`); do not edit |
| `frontend/` | the React + Vite page: a 3-row sample of `scent_ratings`, and the smell quiz that shows the model's persona and top 3 products |
| `schema.sql`, `load_schema.py`, `scent_ratings.csv` | the database table and its data |
| `Dockerfile` | two-stage Railway build: Node builds `frontend/`, then the Python image copies `frontend/dist` and gunicorn serves it on `0.0.0.0:$PORT`; set `DATABASE_URL` to `${{Postgres.DATABASE_URL}}` in the app service's Variables |
