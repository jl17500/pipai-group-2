"""Private preview entry point. Use app:app for production."""
from app import app
from backend.preview_profiles import enable

enable(app)
