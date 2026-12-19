"""Fit one shared feedback model and compare on pgue25's existing Amazon splits.

Install numpy for fitting only. Input order is amazon_clean.csv, amazon_candles.csv.
Only exact app ASINs are used. No survey labels or profile data are needed.
"""
import argparse
import csv
import json
from collections import defaultdict
from itertools import combinations
from random import Random
from statistics import mean

from backend.library_api import CATALOG, MATCHER, MIXES
from model.personalization import Matcher
from model.feedback import HISTORY_LIMIT, affinity, estimate, features, shrink


def read(path, category):
    train, tests, items = defaultdict(list), defaultdict(list), defaultdict(list)
    missing = 0
    with open(path, newline="", encoding="utf-8-sig") as src:
        for row in csv.DictReader(src):
            pid, user, stars = row["parent_asin"], row["user_id"], float(row["rating"])
            if pid not in MATCHER.items or MATCHER.items[pid]["category"] != category:
                missing += 1
                continue
            if row["split"] == "train":
                train[user].append((pid, stars))
                items[pid].append(stars)
            elif row["split"] == "test":
                tests[user].append((pid, stars))
            else:
                raise ValueError("Unexpected split")
    total = sum(sum(v) for v in items.values())
    n = sum(map(len, items.values()))
    print(category, n, "training rows,", missing, "unmatched rows")
    return train, tests, items, total, n


def example(data, user, pid, removed=None):
    train, _, items, total, n = data
    # During fitting, remove the target from all statistics, including global mean.
    cut = int(removed is not None)
    center = (total - (removed or 0)) / (n - cut)
    item = shrink(sum(items[pid]) - (removed or 0), len(items[pid]) - cut, center)
    history = [(p, s) for p, s in train[user] if p != pid][:HISTORY_LIMIT]
    weights = [affinity(MATCHER.tags[pid], MATCHER.tags[p]) for p, _ in history]
    mass = sum(weights)
    weighted = sum(w * s for w, (_, s) in zip(weights, history))
    return features(center, item, sum(s for _, s in history), len(history), weighted, mass), mass, weighted


def coverage_check(data):
    """Vary available information on the same held-out items, holding people fixed."""
    train, tests, *_ = data
    for max_notes, max_history in ((None, HISTORY_LIMIT), (1, HISTORY_LIMIT), (None, 2), (1, 2)):
        tags = {p["id"]: set(p["notes"][:max_notes]) for p in CATALOG}
        eligible = total = 0
        for user, rows in tests.items():
            history = train[user][:max_history]
            if not history:
                continue
            for pid, _ in rows:
                total += 1
                eligible += sum(affinity(tags[pid], tags[p]) for p, _ in history) >= 0.1
        if total:
            print(f"Notes {max_notes or 'all'}, history up to {max_history}: {eligible}/{total} ({eligible/total:.1%})")


def fit(datasets):
    import numpy as np
    x, y, weights = [], [], []
    for data in datasets:
        train, _, _, total, n = data
        for user, rows in train.items():
            if len(set(p for p, s in rows)) != len(rows):
                raise ValueError("Duplicate training rating")
            for pid, stars in rows:
                x.append(example(data, user, pid, stars)[0])
                y.append(stars - (total - stars) / (n - 1))
                weights.append(1 / (len(train) * len(rows)))
    x, y = np.array(x), np.array(y)
    xtw = x.T * (np.array(weights) / np.mean(weights))
    return np.linalg.solve(xtw @ x + np.diag([0, 20, 20, 20]), xtw @ y).tolist()


def pair_accuracy(group, col):
    results = []
    for a, b in combinations(group, 2):
        if a[0] == b[0]:
            continue
        margin = (a[0] - b[0]) * (a[col] - b[col])
        results.append(0.5 if margin == 0 else float(margin > 0))
    return mean(results) if results else None


def evaluate(data, models, serving):
    train, tests, items, total, n = data
    people = []
    supported = []
    eligible = held_out = 0
    for user, rows in tests.items():
        if not train[user]:
            continue
        group = []
        _, served = serving.scores(None, [dict(id=p, stars=s) for p, s in train[user]])
        for pid, stars in rows:
            if any(p == pid for p, _ in train[user]):
                raise ValueError("Train/test overlap for a person and product")
            x, mass, weighted = example(data, user, pid)
            notes = round((3 + weighted) / (1 + mass), 2) if mass >= 0.1 else 3
            eligible += pid in served
            held_out += 1
            group.append((stars, x[1], notes, *(estimate(w, x) for w in models), served.get(pid)))
        if pair_accuracy(group, 1) is not None:
            people.append([pair_accuracy(group, j) for j in range(1, len(group[0]) - 1)])
        offered = [r for r in group if r[-1] is not None]
        if pair_accuracy(offered, 1) is not None:
            supported.append([pair_accuracy(offered, 1), pair_accuracy(offered, -1)])
    print(len(people), "people with comparable pairs")
    print("App estimates without quiz:", eligible, "of", held_out, "held-out items")
    if supported:
        base, served = zip(*supported)
        print(f"On scored pairs only ({len(supported)} people) popularity {mean(base):.1%}, app {mean(served):.1%}")
    if not people:
        return
    for j, label in enumerate(("popularity", "notes", "shared", "category only", "transfer only")):
        diffs = [p[j] - p[0] for p in people]
        rng = Random(0)
        boot = sorted(mean(rng.choices(diffs, k=len(diffs))) for _ in range(2000))
        print(f"{label}: {mean(p[j] for p in people):.1%}, delta {mean(diffs):+.1%} "
              f"(paired 95% interval {boot[49]:+.1%} to {boot[1949]:+.1%})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("perfume")
    parser.add_argument("candle")
    parser.add_argument("--output", help="Write shared weights and training-only item effects to a new JSON file")
    args = parser.parse_args()
    datasets = [read(args.perfume, "perfume"), read(args.candle, "candle")]
    print("Reviewer IDs in both training sets:", len(datasets[0][0].keys() & datasets[1][0].keys()))
    shared = fit(datasets)
    separate = [fit([d]) for d in datasets]
    print("shared", shared, "separate", separate)
    centers, effects = {}, {}
    for category, (_, _, products, total, n) in zip(("perfume", "candle"), datasets):
        centers[category] = total / n
        for pid, values in products.items():
            if values:
                effects[pid] = round(shrink(sum(values), len(values), total / n), 8)
    artifact = dict(weights=shared, centers=centers, effects=effects)
    serving = Matcher(CATALOG, MIXES, artifact)
    for i, data in enumerate(datasets):
        print(("perfume", "candle")[i], data[3] / data[4])
        coverage_check(data)
        evaluate(data, (shared, separate[i], separate[1-i]), serving)

    if args.output:
        with open(args.output, "x") as out:
            json.dump(artifact, out, sort_keys=True, indent=2)
            out.write("\n")
