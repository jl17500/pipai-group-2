"""Offline, private export of eligible ratings for recommendation evaluation only."""
from collections import Counter
import csv
from hashlib import sha256
import hmac
import os
from pathlib import Path

import psycopg

from backend.library_api import CATALOG, GRIDS
from backend.database import database_url
from tools.reports.eligibility import EVALUATION_ROWS

BY_ID = {p["id"]: p for p in CATALOG}
RANKS = tuple(f"{g}_{o}" for g, opts in GRIDS.items() for o in opts)
SNAPSHOT_FIELDS = ("prior_count", "candidate", "candidate_version", "quiz_only",
                   "no_amazon", "no_amazon_version", "popularity", "popularity_version",
                   "ensemble", "ensemble_count", "ensemble_version",
                   "calibrated", "calibrated_count", "calibrated_version",
                   "review_count", "match_seen", "reviews_seen")
FIELDS = ("user_id", "product_id", "category", "family", "notes", "rating", "rated_at",
          "first_rated_at", "first_rating", "prior_prediction", "prediction_version",
          "source", "entry_point", "quiz_version", "quiz_rank", "quiz_prediction", "quiz_wildcard",
          *SNAPSHOT_FIELDS, *RANKS)


def shelf_rows(db, key):
    # Keep current ratings distinct from the first labels used for paired evaluation.
    query = f"""
        select r.profile_id, r.product_id, r.stars, (r.rated_at at time zone 'UTC')::date,
               s.model_version, s.shown_rank, s.predicted_rating, s.wildcard,
               (r.first_rated_at at time zone 'UTC')::date, r.prior_prediction, r.prediction_version,
               r.comparison, {", ".join("q." + k for k in RANKS)}
        {EVALUATION_ROWS}
        order by r.rated_at, r.product_id, r.profile_id
    """
    for (uid, pid, stars, when, version, rank, predicted, wildcard,
         first, prior, policy, snapshot, *ranks) in db.execute(query):
        item = BY_ID.get(pid)
        if item is None:
            raise ValueError(f"Missing catalog item {pid}. Restore its metadata before exporting.")
        person = hmac.new(key, uid.encode(), sha256).hexdigest()
        yield dict(user_id=person, product_id=pid, category=snapshot.get("category", item["category"]),
                   family=item["family"], notes=";".join(item["notes"]), rating=stars,
                   rated_at=when.isoformat(), source="quiz_suggestion" if version else "other_or_unknown",
                   quiz_version=version, quiz_rank=rank, quiz_prediction=predicted, quiz_wildcard=wildcard,
                   first_rated_at=first.isoformat(), first_rating=snapshot["stars"], prior_prediction=round(prior, 2),
                   prediction_version=policy, entry_point=snapshot["source"],
                   **{k: snapshot.get(k) for k in SNAPSHOT_FIELDS}, **dict(zip(RANKS, ranks)))


def main():
    key = os.environ.get("RESEARCH_EXPORT_KEY", "").encode()
    if len(key) < 32:
        raise SystemExit("Set RESEARCH_EXPORT_KEY to a private random key of 32+ bytes.")
    root = Path(__file__).resolve().parents[2] / "private_exports"
    root.mkdir(mode=0o700, exist_ok=True)
    target = root / "shelf.csv"
    # Validate before writing. This file contains sensitive pseudonymous data.
    with psycopg.connect(database_url()) as db:
        db.read_only = True
        rows = list(shelf_rows(db, key))
    with target.open("x", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    cells = Counter((r["category"], r["user_id"]) for r in rows)
    for cat in sorted({p["category"] for p in CATALOG}):
        counts = [n for (category, user), n in cells.items() if category == cat]
        print(cat, sum(counts), "ratings from", len(counts), "profiles")
        by_policy = {}
        for row in rows:
            if row["category"] != cat or row["prediction_version"] is None:
                continue
            group = (row["prediction_version"], row["source"])
            by_policy.setdefault(group, []).append(row)
        for group, samples in sorted(by_policy.items()):
            errors = [abs(r["first_rating"] - r["prior_prediction"]) for r in samples if r["prior_prediction"] is not None]
            mae = round(sum(errors) / len(errors), 3) if errors else "n/a"
            print(" ", *group, f"{len(errors)}/{len(samples)} scored, mean absolute error {mae} stars")
    print(sum(n >= 2 for n in Counter(uid for _, uid in cells).values()), "profiles span multiple categories")


if __name__ == "__main__":
    main()
