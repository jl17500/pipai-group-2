FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.15-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=frontend /frontend/dist ./frontend/dist
ENV SCENTBOOK_PRODUCTION=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
# Railway provides PORT; listen on all interfaces so it can reach the app.
CMD exec gunicorn --workers 2 --timeout 30 --max-requests 1000 --max-requests-jitter 100 --limit-request-line 4096 --limit-request-fields 60 --bind 0.0.0.0:${PORT:-8000} app:app
