import os
from pathlib import Path


def database_url():
    url = os.environ.get("DATABASE_URL")
    if url:
        return url.strip()
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        raise SystemExit("Set DATABASE_URL, or put it in .env.")
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        key = key.strip().lower().replace(" ", "_")
        if key in {"database_url", "databaseurl"}:
            return value.strip().strip("'\"")
    raise SystemExit(".env has no DATABASE_URL.")
