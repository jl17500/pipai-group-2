"""Offline Step 2 replay. No model fitting, client predictions or database writes."""
from itertools import groupby

import psycopg

from backend.database import database_url
from model.calibration import calibrated_prediction, valid_score
from tools.reports.eligibility import EVALUATION_ROWS
from tools.reports.model_comparison import difference, summarize

MODELS = ("live", "quiz_only", "no_amazon", "capped_replay", "scent_only")
QUERY = f"""
    select r.profile_id, r.first_rated_at, r.prediction_version, r.prediction_response_id,
           r.prior_prediction, r.comparison
    {EVALUATION_ROWS}
    order by r.profile_id, r.first_rated_at
"""


def replay(records):
    """Use only unambiguous prefixes of a single quiz and policy per account."""
    for member, account in groupby(records, key=lambda r: r[0]):
        live_pairs, quiz_pairs = [], []
        after_dislike = False
        context = None
        for _, batch in groupby(account, key=lambda r: r[1]):
            batch = list(batch)
            if len(batch) != 1:
                break
            _, _, version, quiz_id, live, snap = batch[0]
            policy = version, quiz_id, snap.get("no_amazon_version")
            # Missing snapshots, retakes and deletions can make past inputs unrecoverable.
            if snap.get("prior_count") != len(live_pairs) or (context and policy != context):
                break
            context = policy
            quiz = snap.get("quiz_only")
            if not all(valid_score(x) for x in (live, quiz, snap.get("stars"))):
                break
            live = round(live, 2)
            capped, count = calibrated_prediction(live, live_pairs)
            scent, _ = calibrated_prediction(quiz, quiz_pairs)
            stars = snap["stars"]
            yield dict(member=member, prior_count=count, after_dislike=after_dislike, stars=stars,
                       live=live, quiz_only=quiz, no_amazon=snap.get("no_amazon"),
                       capped_replay=capped, scent_only=scent)
            live_pairs.append((stars, live))
            quiz_pairs.append((stars, quiz))
            after_dislike |= stars <= 2


def report(db):
    db.execute("set transaction isolation level repeatable read, read only")
    records = db.execute(QUERY).fetchall()
    rows = list(replay(records))
    lines = ["# Offline Step 2 replay", "",
             f"{len(rows)} of {len(records)} eligible snapshots have a usable history.",
             "Mean absolute error in stars, equally weighted by account. Lower is better.",
             "Both capped scores are retrospective. The stored No Amazon forecast uses scent similarity.",
             "", "| Group | Ratings | Accounts | Live | Quiz | No Amazon | Capped live | Capped quiz |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    after = [r for r in rows if r["after_dislike"]]
    differences = []
    for label, selected in (("All", rows), ("3+ earlier", [r for r in rows if r["prior_count"] >= 3]),
                            ("After a dislike", after), ("Likes after a dislike", [r for r in after if r["stars"] >= 4])):
        stats = summarize(selected, models=MODELS, paired=True)
        if stats:
            cells = " | ".join(f"{value:.3f}" for value in stats["errors"])
            lines.append(f"| {label} | {stats['ratings']} | {stats['people']} | {cells} |")
            for key, name in (("capped_replay", "Capped live"), ("scent_only", "Capped quiz")):
                differences.append(f"- {label} · " + difference(name, stats[key + "_delta"]))
        else:
            lines.append(f"| {label} | 0 | 0 | — | — | — | — | — |")
    return "\n".join([*lines, "", *differences, "",
                      "Comparisons share the same ratings in each row. Intervals resample accounts.",
                      "These self-selected ratings cannot establish an improvement in recommendation order."])


if __name__ == "__main__":
    with psycopg.connect(database_url(), connect_timeout=5) as db:
        print(report(db))
