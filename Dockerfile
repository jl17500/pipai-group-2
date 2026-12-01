FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Railway provides PORT; listen on all interfaces so it can reach the app.
CMD gunicorn --bind 0.0.0.0:${PORT:-8000} app:app
