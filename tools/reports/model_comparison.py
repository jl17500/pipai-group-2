"""Compare pre-rating forecasts on exactly the same eligible first ratings."""
from collections import defaultdict
from statistics import mean

import psycopg

from backend.database import database_url
from model.ensemble import INPUTS
from tools.evaluation.product_balance import product_weights
from tools.reports.eligibility import EVALUATION_ROWS
from tools.reports.pilot_report import interval

MODELS = (*INPUTS, "ensemble")
LABELS = ("Live", "Quiz only", "Experimental", "No Amazon", "Popularity", "Ensemble")


def delta_key(model):
    # Keep the existing report keys for callers that consume three-model results.
    return "quiz_delta" if model == "quiz_only" else model + "_delta"


def summarize(rows, *, paired=False, models=("live", "candidate", "quiz_only")):
    """Each account has equal weight, even when it contributes many ratings."""
    errors = defaultdict(list)
    for row in rows:
        if all(row.get(key) is not None for key in models):
            errors[row["member"]].append(tuple(abs(row[k] - row["stars"]) for k in models))
    if not errors:
        return None
    by_person = [tuple(map(mean, zip(*values))) for values in errors.values()]
    result = dict(people=len(by_person), ratings=sum(map(len, errors.values())),
                  errors=tuple(map(mean, zip(*by_person))))
    if paired:
        for i, model in enumerate(models[1:], 1):
            result[delta_key(model)] = interval([values[i] - values[0] for values in by_person])
    return result


def product_delta(rows):
    """Check whether frequently rated products drive the advantage over public averages."""
    products = [r["product"] for r in rows]
    return mean(w * (abs(r["popularity"] - r["stars"]) - abs(r["live"] - r["stars"]))
                for r, w in zip(rows, product_weights(products)))


def comparison_table(rows):
    primary = [r for r in rows if r["prior_count"] >= 3]
    categories = sorted({r.get("category", "unknown") for r in rows})
    history = (("0", 0, 1), ("1–2", 1, 3), ("3–4", 3, 5), ("5–9", 5, 10), ("10+", 10, float("inf")))
    lines = ["| Group | Eligible | Paired | Accounts | Live | Quiz only | Experimental | No Amazon | Popularity | Ensemble |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]

    def add(label, selected, models=MODELS, paired=False):
        stats = summarize(selected, models=models, paired=paired)
        if stats:
            errors = dict(zip(models, stats["errors"]))
            cells = " | ".join(f"{errors[k]:.3f}" if k in errors else "—" for k in MODELS)
            lines.append(f"| {label} | {len(selected)} | {stats['ratings']} | {stats['people']} | {cells} |")
        elif selected or paired:
            lines.append(f"| {label} | {len(selected)} | 0 | 0 | — | — | — | — | — | — |")
        return stats

    add("All", rows)
    main = add("3+ (primary)", primary, paired=True)
    for name, low, high in history:
        add(name + " earlier", [r for r in rows if low <= r["prior_count"] < high])
    for category in categories:
        add(f"Category · {category}", [r for r in rows if r.get("category", "unknown") == category])
    for key, title in (("match_seen", "Match"), ("reviews_seen", "Reviews")):
        for flag, status in ((True, "visible"), (False, "no view recorded"), (None, "unknown")):
            add(f"{title} · {status}", [r for r in rows if r.get(key) is flag])
    for label, source in (("Log a scent", "log"), ("Product details", "detail")):
        add(label, [r for r in rows if r["source"] == source])
    add("Quiz suggestion", [r for r in rows if r["suggested"]])
    add("Other or unknown", [r for r in rows if not r["suggested"]])
    for label, low, high in (("1–99", 1, 100), ("100–999", 100, 1000), ("1,000+", 1000, float("inf"))):
        add(label + " reviews", [r for r in rows if low <= (r.get("review_count") or 0) < high])

    # Keep coverage for products without public reviews and for older three-model snapshots.
    available = MODELS[:4] if any(r.get("no_amazon") is not None for r in rows) else MODELS[:3]
    if any(r.get("ensemble") is not None for r in rows):
        available = (*available, "ensemble")
    add("All · no public score required", rows, available)
    add("3+ · no public score required", primary, available)
    missing = [r for r in rows if r.get("popularity") is None]
    if missing:
        for category in categories:
            add(f"No public score · {category}", [r for r in missing if r.get("category", "unknown") == category],
                available)
        for name, low, high in history:
            add(f"No public score · {name} earlier", [r for r in missing if low <= r["prior_count"] < high],
                available)
    if not main:
        return lines + ["", "No six-way comparisons after three earlier ratings yet."]

    lines.extend(["", "### After three earlier ratings", "",
                  "Each difference is the named model’s error minus live error. Positive values favor live.", ""])
    for label, key in zip(LABELS[1:], MODELS[1:]):
        delta = main[delta_key(key)]
        ci = delta["ci95"]
        bounds = f"95% interval [{ci[0]:+.3f}, {ci[1]:+.3f}]" if ci else "fewer than five accounts"
        lines.append(f"- {label} minus live error {delta['mean']:+.3f} stars ({bounds})")

    ci = main["popularity_delta"]["ci95"]
    if not ci:
        conclusion = "Too few accounts to judge whether live beats popularity."
    elif ci[0] > 0:
        conclusion = "Live had lower error than popularity on these ratings."
    elif ci[1] < 0:
        conclusion = "Popularity had lower error than live on these ratings."
    else:
        conclusion = "The interval includes zero. There is no clear winner between live and popularity."
    matched = [r for r in primary if all(r.get(k) is not None for k in MODELS)]
    n = len({r["product"] for r in matched})
    lines.extend(["", conclusion,
                  f"Giving each of {n} products equal weight gives a popularity minus live difference "
                  f"of {product_delta(matched):+.3f} stars."])
    return lines


def report(db):
    db.execute("set transaction isolation level repeatable read, read only")
    groups = defaultdict(list)
    for member, product, live, version, suggested, snapshot in db.execute(f"""
            select r.profile_id, r.product_id, r.prior_prediction, r.prediction_version,
                   s.product_id is not null, r.comparison
            {EVALUATION_ROWS}
            order by r.profile_id, r.product_id"""):
        versions = (version, snapshot["candidate_version"], snapshot.get("no_amazon_version", "unavailable"),
                    snapshot.get("popularity_version", "unavailable"), snapshot.get("ensemble_version", "unavailable"))
        groups[versions].append(dict(snapshot, member=member, product=product, suggested=suggested, live=round(live, 2)))
    people = {r["member"] for rows in groups.values() for r in rows}
    lines = ["# Prediction comparison", "", f"Accounts with eligible first ratings · {len(people)}", "",
             "Mean absolute error in stars. Lower is better. Each account has equal weight.",
             "Paired counts include only ratings with every forecast in that row. Dashes indicate missing comparisons.",
             "Popularity uses the published star average. Review volume measures how widely reviewed a product is."]
    lines.append("The ensemble averages available scores equally. The primary comparison requires all five inputs.")
    if not groups:
        lines.append("No paired first ratings yet.")
    for (version, candidate, profile, popularity, ensemble), rows in sorted(groups.items()):
        lines.extend(["", f"## Live `{version}` vs experimental `{candidate}`", "",
                      f"No Amazon `{profile}` · Popularity `{popularity}` · Ensemble `{ensemble}`", ""])
        lines.extend(comparison_table(rows))
    lines.extend(["", "### Interpretation", "",
                  "Visibility refers to the current tab before saving. A suggestion may never have been seen.",
                  "Other tabs and past visits can hide earlier exposure. Users choose what to rate.",
                  "Intervals resample accounts. Small samples are preliminary. This measures agreement with stars, "
                  "not the effect of showing a recommendation."])
    return "\n".join(lines)


if __name__ == "__main__":
    with psycopg.connect(database_url(), connect_timeout=5) as db:
        print(report(db))
