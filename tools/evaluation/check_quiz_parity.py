"""Replay the December 16 preview through the production API on a disposable database."""
import hashlib
import json
import os
from unittest.mock import patch

# Captured from commit 2dfe8f4 with the expanded private perfume fingerprints
# and SCENTBOOK_FOURTH_PICK=1. Only the digest of synthetic responses is stored.
EXPECTED = "a26a3494238584cb62e276c2f1ec88edab01d281b743ac51c674df336d0ffce1"


def check():
    test_db = os.environ.get("TEST_DATABASE_URL")
    if not test_db or test_db == os.environ.get("DATABASE_URL"):
        raise SystemExit("Set TEST_DATABASE_URL to a separate disposable PostgreSQL database.")
    os.environ["DATABASE_URL"] = test_db
    # Replay the same catalog as the recorded preview. The full catalog
    # (including new estimates and eligible picks) runs in test_catalog_additions.
    with patch("model.personalization.ADDITIONS", []), patch("model.personalization.AMAZON_CARE", []):
        from app import app
        from backend.library_api import CATALOG
    if len(CATALOG) != 4133:
        raise RuntimeError("Run the preview replay in a fresh process with its original catalog.")
    from tests.test_library import create_user
    from tools.evaluation.cold_start_audit import scenarios
    from model.quiz_preferences import RANKS

    if app.config.get("PREVIEW_HANDLER") or app.config.get("PREVIEW_PROFILES"):
        raise RuntimeError("Test profiles enabled on the production entry point")
    records = []

    def post(route, **payload):
        response = client.post("/api/" + route, json=payload)
        if response.status_code != 200:
            raise RuntimeError(f"Quiz {i}, {route}: HTTP {response.status_code}")
        state = response.get_json()
        estimates = json.dumps(state["estimates"], sort_keys=True).encode()
        records.append([i, route, state["matches"], hashlib.sha256(estimates).hexdigest()])
        return state["matches"]

    for i, quiz in enumerate(scenarios()):
        client = app.test_client()
        client.get("/api/profile")
        create_user(client)
        answers = {k: quiz[k] for k in RANKS}
        answers["preferences"] = dict(mode="rank", lean=None, avoid={}, strength="any")
        picks = post("matches", answers=answers)
        if i % 24 == 0:
            post("matches")
            post("matches", swap=picks[3]["id"])
            post("rate", id=picks[0]["id"], stars=1.5)
            post("matches", answers=answers)
            post("rate", id=picks[0]["id"], stars=4.5)
            post("matches", answers=answers)

    actual = hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()
    if actual != EXPECTED:
        raise SystemExit(f"Preview mismatch ({actual}). Check catalog, settings, scores and order.")
    print("Matched the original preview on 288 quizzes and 72 follow-up actions.")


if __name__ == "__main__":
    check()
