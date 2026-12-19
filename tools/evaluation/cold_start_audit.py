"""Reproducible catalog and ranking diagnostics. No accounts, ratings, or network needed."""
import argparse
from collections import Counter, defaultdict
from itertools import permutations
import json
from pathlib import Path
import random
from statistics import mean

from backend.library_api import CATALOG, MIXES
from model.cold_start import (build, catalog_hash, cue_links, favorite_evidence, preferences,
                              promotion_links, tie_scores)
from model.personalization import Matcher, score_for
from model.recommender import top_family
from model.survey_model import GRIDS


def scenarios(aligned=False):
    """Balance each grid. The stress test repeats the same order across grids."""
    rng = random.Random(1729)
    for _ in range(1 if aligned else 12):
        orders = {g: list(permutations(range(1, 5))) for g in GRIDS}
        if not aligned:
            for values in orders.values():
                rng.shuffle(values)
        for i in range(24):
            answers = dict(gender="Prefer not to say", age_range="21-24",
                           employment="Student", wear_frequency="Everyday")
            for grid, options in GRIDS.items():
                answers.update({f"{grid}_{o}": r for o, r in zip(options, orders[grid][i])})
            yield answers


def percent(x, n):
    return round(100 * x / n, 4) if n else None


def high_matches(counts):
    # Match the UI rounding of two-decimal predictions to whole percentages.
    return percent(sum(n for s, n in counts.items() if s >= 4.48), counts.total())


def exposure(batches):
    ids = [row["product_id"] for batch in batches for row in batch]
    stars = [row["predicted_rating"] for batch in batches for row in batch]
    counts = Counter(ids)
    peaks = Counter(batch[0]["product_id"] for batch in batches)
    return dict(distinct_products=len(counts), distinct_first_picks=len(peaks),
                most_common_first_pick=peaks.most_common(1)[0],
                mean_stars=round(mean(stars), 4), pct_at_least_4_5=percent(sum(s >= 4.5 for s in stars), len(stars)),
                pct_at_5=percent(stars.count(5), len(stars)), displayed_90_plus=high_matches(Counter(stars)),
                category_slots=dict(Counter(ITEMS[k]["category"] for k in ids)))


ITEMS = {p["id"]: p for p in CATALOG}


def fourth_comparison(before, after, changes):
    losses = []
    for old, new in zip(before, after):
        if old[:3] != new[:3] or old[4:] != new[4:]:
            raise AssertionError("Fourth-pick experiment changed a protected slot")
        loss = round(old[3]["predicted_rating"] - new[3]["predicted_rating"], 2)
        if not 0 <= loss <= .20:
            raise AssertionError("Fourth pick outside the match tolerance")
        losses.append(loss)
    return dict(exposure=exposure(after),
                fourth_changes=changes["changed"],
                categories_before=len(exposure(before)["category_slots"]),
                categories_after=len(exposure(after)["category_slots"]),
                mean_favorites_before=round(changes["before"] / len(before), 4),
                mean_favorites_after=round(changes["after"] / len(before), 4),
                mean_fourth_star_loss=round(mean(losses), 4),
                max_fourth_star_loss=max(losses))


def audit(fingerprints, aligned=False):
    matcher = Matcher(CATALOG, MIXES)
    links = {k: cue_links(fp) for k, fp in fingerprints.items()}
    eligible = promotion_links(links, CATALOG)
    groups = defaultdict(list)
    for pid, p in ITEMS.items():
        groups[p["category"]].append(pid)
    categories = {}
    for category, ids in groups.items():
        rows = [fingerprints[pid] for pid in ids]
        categories[category] = dict(products=len(rows), with_notes=sum(bool(r["notes"]) for r in rows),
            quiz_evidence=sum(bool(links[pid]) for pid in ids),
            with_layers=sum(bool(r["layers"]) for r in rows),
            with_candle_title=sum("candle title" in r["sources"] for r in rows),
            excluded_from_note_scoring=sum(r["status"] == "excluded" for r in rows))
    all_scores = Counter()
    category_counts = defaultdict(Counter)
    prior, experiment, tie_sizes, changes = [], [], [], Counter()
    fourth, hits = [], Counter()
    for a in scenarios(aligned):
        scores = matcher.scores(a, [])
        args = (scores, top_family(a), a["gender"], set())
        old = matcher.rank(*args)
        ties = tie_scores(links, a)
        new = matcher.rank(*args, note_ties=ties)
        favorites = favorite_evidence(eligible, a)
        alternative = matcher.rank(*args, note_ties=ties, favorites=favorites)
        if new[3] != alternative[3]:
            src, dst = new[3]["product_id"], alternative[3]["product_id"]
            old_count, old_strength = favorites.get(src, (0, 0))
            count, strength = favorites[dst]
            if count <= old_count or strength <= old_strength or ties[dst] <= max(0, ties.get(src, 0)):
                raise AssertionError("Replacement lacks stronger quiz evidence")
            if alternative[3]["predicted_rating"] != score_for(ITEMS[dst], scores):
                raise AssertionError("Replacement must retain its own prediction")
        fourth.append(alternative)
        hits["changed"] += new[3] != alternative[3]
        for key, batch in (("before", new), ("after", alternative)):
            hits[key] += favorites.get(batch[3]["product_id"], (0, 0))[0]
        prior.append(old)
        experiment.append(new)
        counts = Counter()
        for category, ids in groups.items():
            values = Counter(score_for(ITEMS[k], scores) for k in ids)
            category_counts[category].update(values)
            counts.update(values)
        all_scores.update(counts)
        tie_sizes.append(counts[max(counts)])
        before, after = [[p["product_id"] for p in batch] for batch in (old, new)]
        changes["first_pick_changed"] += before[0] != after[0]
        changes["top_five_members_changed"] += set(before) != set(after)
        changes["changed_star_sequence"] += [r["predicted_rating"] for r in old] != [r["predicted_rating"] for r in new]
        changes["shared_slots"] += len(set(before) & set(after))
    for name, counts in category_counts.items():
        categories[name]["pct_at_least_4_5"] = percent(sum(n for s,n in counts.items() if s>=4.5), counts.total())
        categories[name]["displayed_90_plus"] = high_matches(counts)
    return dict(profiles=len(prior), categories=categories,
                catalog=dict(mean_stars=round(sum(s*n for s,n in all_scores.items()) / all_scores.total(), 4),
                             pct_at_least_4_5=percent(sum(n for s,n in all_scores.items() if s>=4.5), all_scores.total()),
                             pct_at_5=percent(all_scores[5], all_scores.total()), displayed_90_plus=high_matches(all_scores),
                             multiple_best_scores=sum(n>1 for n in tie_sizes),
                             mean_tied_at_best=round(mean(tie_sizes), 2)),
                original=exposure(prior), quiz_notes=exposure(experiment), differences=dict(changes),
                favorite_fourth=fourth_comparison(experiment, fourth, hits))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--perfumes", type=Path, help="Optional local scent-models/data/kaggle_products.csv")
    parser.add_argument("--out", type=Path, default=Path("data/cold-start"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    fps = build(CATALOG, args.perfumes)

    def write(name, payload):
        (args.out / name).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf8")

    write("fingerprints.json", dict(catalog=catalog_hash(CATALOG), version=1, products=fps))
    example = next(scenarios())
    write("example.json", dict(answers=example, preferences=preferences(example)))
    result = audit(fps)
    write("audit.json", result)
    write("aligned.json", audit(fps, aligned=True))
    print(json.dumps({k:v for k,v in result.items() if k!="categories"}, indent=2))


if __name__ == "__main__":
    main()
