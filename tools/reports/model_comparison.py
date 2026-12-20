"""Compare the three pre-rating forecasts on the same eligible first ratings."""
from collections import defaultdict
from statistics import mean

import psycopg

from backend.database import database_url
from tools.reports.pilot_report import interval


def summarize(rows, *, paired=False):
    # Give someone with one rating the same weight as someone with fifty.
    errors = defaultdict(list)
    for row in rows:
        errors[row["member"]].append(tuple(abs(row[key] - row["stars"])
                                           for key in ("live", "candidate", "quiz_only")))
    by_person = [tuple(map(mean, zip(*values))) for values in errors.values()]
    if not by_person:
        return None
    result = dict(people=len(by_person), ratings=len(rows), errors=tuple(map(mean, zip(*by_person))))
    if paired:
        result["candidate_delta"] = interval([c - live for live, c, _ in by_person])
        result["quiz_delta"] = interval([q - live for live, _, q in by_person])
    return result


def report(db):
    db.execute("set transaction isolation level repeatable read, read only")
    groups = defaultdict(list)
    for member, live, version, snapshot in db.execute("""
            select s.profile_id, s.prior_prediction, s.prediction_version, s.comparison
            from shelf s join profiles p on s.profile_id=p.id
            where s.comparison is not null and s.stars is not null and s.prior_prediction is not null
              and s.first_rated_at >= coalesce(p.comparison_since, '-infinity')"""):
        if snapshot["candidate"] is not None and snapshot["quiz_only"] is not None:
            groups[version, snapshot["candidate_version"]].append(
                dict(snapshot, member=member, live=round(live, 2)))
    people = {r["member"] for rows in groups.values() for r in rows}
    lines = ["# Prediction comparison", "", f"Accounts with paired ratings · {len(people)}",
             "Mean absolute error in stars. Lower is better. Each account has equal weight."]
    if not groups:
        lines.append("No paired first ratings yet.")
    for (version, candidate), rows in sorted(groups.items()):
        lines.extend(["", f"## Live `{version}` vs experimental `{candidate}`", "",
                      "| Earlier ratings or entry point | Accounts | Ratings | Live | Experimental | Quiz only |",
                      "|---|---:|---:|---:|---:|---:|"])
        primary = [r for r in rows if r["prior_count"] >= 3]
        paired = summarize(primary, paired=True)
        for name, selected in [
            ("All", rows),
            ("0", [r for r in rows if r["prior_count"] == 0]),
            ("1–2", [r for r in rows if 1 <= r["prior_count"] < 3]),
            ("3–4", [r for r in rows if 3 <= r["prior_count"] < 5]),
            ("5–9", [r for r in rows if 5 <= r["prior_count"] < 10]),
            ("10+", [r for r in rows if r["prior_count"] >= 10]),
            ("Log a scent", [r for r in rows if r["source"] == "log"]),
            ("Product details", [r for r in rows if r["source"] == "detail"]),
            ("3+ (primary)", primary),
        ]:
            stats = paired if selected is primary else summarize(selected)
            if stats:
                cells = " | ".join(f"{v:.3f}" for v in stats["errors"])
                lines.append(f"| {name} | {stats['people']} | {stats['ratings']} | {cells} |")
            else:
                lines.append(f"| {name} | 0 | 0 | — | — | — |")
        lines.append("")
        if not paired:
            lines.append("No comparisons after three earlier ratings yet.")
            continue
        lines.append("After 3+ earlier ratings, a negative difference favors the named model over live.")
        for label, key in (("Experimental", "candidate_delta"), ("Quiz only", "quiz_delta")):
            delta = paired[key]
            ci = delta["ci95"]
            bounds = f"95% interval [{ci[0]:+.3f}, {ci[1]:+.3f}]" if ci else "fewer than five accounts"
            lines.append(f"- {label} minus live error {delta['mean']:+.3f} stars ({bounds})")
    lines.extend(["", "Users choose products and may have seen predictions. Entry point does not establish blinding."])
    return "\n".join(lines)


if __name__ == "__main__":
    with psycopg.connect(database_url(), connect_timeout=5) as db:
        print(report(db))
