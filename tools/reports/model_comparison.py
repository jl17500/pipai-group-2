"""Compare pre-rating forecasts on exactly the same eligible first ratings."""
from collections import defaultdict
from statistics import mean

import psycopg

from backend.database import database_url
from model.ensemble import INPUTS
from tools.evaluation.product_balance import product_weights
from tools.reports.eligibility import EVALUATION_ROWS
from tools.reports.pilot_report import interval

LEGACY_MODELS = (*INPUTS, "ensemble")
MODELS = ("live", "quiz_only", "no_amazon", "popularity", "calibrated")
LABELS = dict(live="Live", quiz_only="Quiz only", candidate="Experimental", no_amazon="No Amazon",
              popularity="Popularity", ensemble="Ensemble", calibrated="Capped personal")


def recorded_models(row):
    """Use the snapshot format, even when one forecast failed or a product lacks reviews."""
    if "calibrated_version" in row or "calibrated" in row:
        if "candidate_version" in row or "candidate" in row:
            return (*LEGACY_MODELS, "calibrated")
        return MODELS
    return LEGACY_MODELS


def delta_key(model):
    # Keep the existing report keys for callers that consume three-model results.
    return "quiz_delta" if model == "quiz_only" else model + "_delta"


def summarize(rows, *, paired=False, models=MODELS):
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


def difference(label, delta):
    ci = delta["ci95"]
    bounds = f"95% interval [{ci[0]:+.3f}, {ci[1]:+.3f}]" if ci else "fewer than five accounts"
    return f"{label} minus live error {delta['mean']:+.3f} stars ({bounds})"


def comparison_table(rows):
    forecasts = recorded_models(rows[0]) if rows else MODELS
    labels = [LABELS[key] for key in forecasts]
    primary = [r for r in rows if r["prior_count"] >= 3]
    categories = sorted({r.get("category", "unknown") for r in rows})
    history = (("0", 0, 1), ("1–2", 1, 3), ("3–4", 3, 5), ("5–9", 5, 10), ("10+", 10, float("inf")))
    lines = ["| Group | Eligible | Paired | Accounts | " + " | ".join(labels) + " |",
             "|---|" + "---:|" * (3 + len(forecasts))]

    def add(label, selected, models=forecasts, paired=False):
        stats = summarize(selected, models=models, paired=paired)
        if stats:
            errors = dict(zip(models, stats["errors"]))
            cells = " | ".join(f"{errors[k]:.3f}" if k in errors else "—" for k in forecasts)
            lines.append(f"| {label} | {len(selected)} | {stats['ratings']} | {stats['people']} | {cells} |")
        elif selected or paired:
            lines.append(f"| {label} | {len(selected)} | 0 | 0 |" + " — |" * len(forecasts))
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
    available = tuple(k for k in forecasts if k != "popularity")
    if forecasts == LEGACY_MODELS:
        available = LEGACY_MODELS[:4] if any(r.get("no_amazon") is not None for r in rows) else LEGACY_MODELS[:3]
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
    if "calibrated" in forecasts:
        # Isolate the correction even when a product has no public review score.
        ready = [r for r in rows if (r.get("calibrated_count") or 0) >= 3]
        direct = add("Live vs capped · 3+ usable pairs", ready, ("live", "calibrated"), paired=True)
        after = [r for r in rows if r.get("after_dislike")]
        add("After a dislike", after, ("live", "calibrated"))
        add("Likes after a dislike", [r for r in after if r["stars"] >= 4], ("live", "calibrated"))
        if direct:
            lines.extend(["", difference("Capped personal (3+ usable pairs)", direct["calibrated_delta"])])
    if not main:
        size = {5: "five", 6: "six", 7: "seven"}[len(forecasts)]
        return lines + ["", f"No {size}-way comparisons after three earlier ratings yet."]

    lines.extend(["", "### After three earlier ratings", "",
                  "Each difference is the named model’s error minus live error. Positive values favor live.", ""])
    for label, key in zip(labels[1:], forecasts[1:]):
        lines.append("- " + difference(label, main[delta_key(key)]))

    ci = main["popularity_delta"]["ci95"]
    if not ci:
        conclusion = "Too few accounts to judge whether live beats popularity."
    elif ci[0] > 0:
        conclusion = "Live had lower error than popularity on these ratings."
    elif ci[1] < 0:
        conclusion = "Popularity had lower error than live on these ratings."
    else:
        conclusion = "The interval includes zero. There is no clear winner between live and popularity."
    matched = [r for r in primary if all(r.get(k) is not None for k in forecasts)]
    n = len({r["product"] for r in matched})
    lines.extend(["", conclusion,
                  f"Giving each of {n} products equal weight gives a popularity minus live difference "
                  f"of {product_delta(matched):+.3f} stars."])
    return lines


def report(db):
    db.execute("set transaction isolation level repeatable read, read only")
    groups = defaultdict(list)
    first_dislike = {}
    for member, product, live, version, first, suggested, snapshot in db.execute(f"""
            select r.profile_id, r.product_id, r.prior_prediction, r.prediction_version, r.first_rated_at,
                   s.product_id is not null, r.comparison
            {EVALUATION_ROWS}
            order by r.profile_id, r.first_rated_at, r.product_id"""):
        # An earlier dislike can predate calibration. Derive this from retained labels only.
        if snapshot["stars"] <= 2:
            first_dislike.setdefault(member, first)
        after_dislike = member in first_dislike and first_dislike[member] < first
        versions = (recorded_models(snapshot), version, snapshot.get("candidate_version", "unavailable"),
                    snapshot.get("no_amazon_version", "unavailable"),
                    snapshot.get("popularity_version", "unavailable"), snapshot.get("ensemble_version", "unavailable"),
                    snapshot.get("calibrated_version", "unavailable"))
        groups[versions].append(dict(snapshot, member=member, product=product, suggested=suggested,
                                     live=round(live, 2), after_dislike=after_dislike))
    people = {r["member"] for rows in groups.values() for r in rows}
    lines = ["# Prediction comparison", "", f"Accounts with eligible first ratings · {len(people)}", "",
             "Mean absolute error in stars. Lower is better. Each account has equal weight.",
             "Paired counts include only ratings with every forecast in that row. Dashes indicate missing comparisons.",
             "Popularity uses the published star average. Review volume measures how widely reviewed a product is."]
    lines.append("The primary row requires every forecast in its version group.")
    if not groups:
        lines.append("No paired first ratings yet.")
    for (models, version, candidate, profile, popularity, ensemble, calibrated), rows in sorted(groups.items()):
        title = "Current" if models == MODELS else "Historical"
        lines.extend(["", f"## {title} · Live `{version}`", "",
                      f"No Amazon `{profile}` · Popularity `{popularity}` · Capped personal `{calibrated}`"])
        if "candidate" in models:
            lines.append(f"Experimental `{candidate}` · Ensemble `{ensemble}`")
        lines.append("")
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
