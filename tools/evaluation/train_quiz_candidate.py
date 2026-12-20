"""Offline experiment only. No participant IDs, ratings or external calls in the fitted file."""
import argparse
import json
from collections import defaultdict
from random import Random
from statistics import mean

import numpy as np

from tools.evaluation.evaluate_ranking import pair_accuracy, read
from tools.evaluation.product_balance import product_weights, shared_categories
from backend.library_api import CATALOG, MIXES
from model.feedback import shrink
from model.personalization import Matcher, score_for, clipped
from model.quiz_candidate import QuizCandidate, WEIGHTS, signals, dot
from model.survey_model import ABOUT_YOU, FAMILIES, GRIDS


def simulate(model, pool, seed, people, scenario):
    rng = Random(seed)
    categories = sorted(pool)
    for _ in range(people):
        def noise(scale=1.):
            return rng.gauss(0., scale)
        taste = {f: noise() for f in FAMILIES}
        note = {}
        answers = {k: rng.choice(v) for k, v in ABOUT_YOU.items()}
        for grid, options in GRIDS.items():
            votes = {}
            for f, opt in zip(FAMILIES, options):
                note[opt] = noise(.9)
                votes[opt] = taste[f] + note[opt] + noise(1.6 if scenario == 'noisy' else .4)
            for i, opt in enumerate(sorted(votes, key=votes.get, reverse=True)):
                answers[f'{grid}_{opt}'] = i + 1
        style = rng.choice([-.5, 0., .5]) + noise(.15)
        # Each category can have a different favorite, or even reverse the usual preference.
        local = {c: {f: noise(.52) for f in FAMILIES} for c in categories}
        reversal = {c: rng.random() < (.35 if scenario == 'reversals' else .10) for c in categories}
        selected = set()
        entries = []
        while len(entries) < 18:
            c = rng.choice(categories)
            pid = rng.choice(pool[c])
            if model.lines[pid] in selected:
                continue
            selected.add(model.lines[pid])
            direction = -1 if reversal[c] else 1
            family = sum(w * (direction*taste[f] + local[c][f]) for f,w in model.shares[pid].items())
            cues = model.links[pid]
            specificity = sum(w * note[o] for o,w in cues.items()) / max(1.,sum(cues.values()))
            if scenario == 'family_only':
                specificity = 0.
            value = 3.6 + style + .72 * family + .58 * specificity + noise(.48)
            entries.append((pid, clipped(round(value*2)/2)))
        yield answers, entries


def fit(features, target, products=None):
    matrix = np.asarray(features)
    if products is not None:
        # Fit counts separately in each training pass. Never count test products.
        scale = np.sqrt(product_weights(products))
        matrix = matrix * scale[:, None]
        target = np.asarray(target) * scale
    return np.linalg.solve(matrix.T @ matrix + 20*np.eye(matrix.shape[1]), matrix.T @ target).round(8).tolist()


def train(model, pool, *, balance_products=False):
    xs, ys, ids = [], [], []
    for quiz, rows in simulate(model, pool, 513, 2000, 'mixed'):
        signal = signals(quiz)
        for pid, y in rows:
            xs.append(model.inputs(pid, signal))
            ys.append(y)
            ids.append(pid)
    prior = fit(xs, ys, ids if balance_products else None)
    xs, ys, ids = [], [], []
    # Learn feedback on fresh people, using only earlier items as predictors.
    for quiz, rows in simulate(model, pool, 810, 1000, 'mixed'):
        signal = signals(quiz)
        history = {}
        for pid, y in rows:
            residual = y - clipped(dot(prior, model.inputs(pid, signal)))
            if history:
                xs.append(model.feedback(pid, history))
                ys.append(residual)
                ids.append(pid)
            history[pid] = residual
    return dict(prior=prior, feedback=fit(xs, ys, ids if balance_products else None))


def summarize(groups):
    stats = {}
    for col, key in enumerate(('reference', 'candidate'), 1):
        pairs = [p for g in groups if (p := pair_accuracy(g, col)) is not None]
        stats[key] = dict(mae=round(mean(mean(abs(r[col]-r[0]) for r in g) for g in groups), 4),
                          pair_accuracy=round(mean(pairs), 4), pair_users=len(pairs))
    rng = np.random.default_rng(119)
    def interval(values):
        samples = rng.choice(values, size=(2000, len(values))).mean(axis=1)
        return np.quantile(samples, [.025, .975]).round(4).tolist()
    stats['mae_delta_95'] = interval([mean(abs(r[2]-r[0])-abs(r[1]-r[0]) for r in g) for g in groups])
    stats['pair_delta_95'] = interval([pair_accuracy(g, 2)-pair_accuracy(g, 1) for g in groups
                                       if pair_accuracy(g, 1) is not None])
    return stats


def trial(model, pool, scenario):
    ref = Matcher(CATALOG, MIXES)
    groups = {0: [], 6: []}
    for quiz, rows in simulate(model, pool, 19992, 200, scenario):
        for count, samples in groups.items():
            history = [dict(id=p, stars=y) for p,y in rows[:count]]
            old = ref.scores(quiz, history)
            # Only score the twelve targets. Unit tests check serving parity.
            signal = signals(quiz)
            def prior(p):
                return clipped(dot(model.weights['prior'], model.inputs(p, signal)))
            errors = {p: y - prior(p) for p,y in rows[:count]}
            samples.append([(y, score_for(model.items[p], old),
                             clipped(prior(p) + dot(model.weights['feedback'], model.feedback(p, errors))))
                            for p,y in rows[6:]])
    return {str(n): summarize(g) for n,g in groups.items()}


def proxy(model, path, category):
    """Test only the incremental correction on a train-only popularity prior.
    The Amazon data have no quiz answers and rate whole products.
    """
    train_rows, tests, items, total, n = read(path, category)
    def baseline(pid, removed=None):
        center = (total - (removed or 0)) / (n - int(removed is not None))
        v = items[pid]
        return clipped(center + shrink(sum(v)-(removed or 0), len(v)-int(removed is not None), center))
    groups = []
    for user, rows in tests.items():
        if not train_rows[user]:
            continue
        errors = {p: y-baseline(p,y) for p,y in train_rows[user][:40]}
        assert not set(errors).intersection(p for p,y in rows)
        groups.append([(y, baseline(p), clipped(baseline(p) + dot(model.weights['feedback'],
                                                                  model.feedback(p,errors)))) for p,y in rows])
    return dict(people=len(groups), **summarize(groups))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--save', action='store_true')
    mode.add_argument('--balance-products', action='store_true',
                      help='Compare equal product weights on simulated training data without saving the model')
    cli.add_argument('--amazon', nargs=2, metavar=('PERFUME', 'CANDLE'))
    cli.add_argument('--report')
    args = cli.parse_args()
    model = QuizCandidate(CATALOG, MIXES, {})
    fit_pool, test_pool = defaultdict(list), defaultdict(list)
    # Hold out whole branded lines across formats, including for evaluation histories.
    lines = sorted(set(model.lines.values()))
    held = set(Random(172).sample(lines, len(lines)//4))
    for pid,p in model.items.items():
        (test_pool if model.lines[pid] in held else fit_pool)[p['category']].append(pid)
    omitted = sorted(fit_pool.keys() ^ test_pool.keys())
    fit_pool, test_pool = shared_categories(fit_pool, test_pool)
    model.weights = train(model, fit_pool, balance_products=args.balance_products)
    result = {'balance_products': args.balance_products, 'omitted_categories': omitted,
              'weights':model.weights, 'held_lines':len(held), 'fit_profiles':3000,
              'test_profiles_per_case':200, 'cases':{}}
    for scenario in ('mixed', 'noisy', 'reversals', 'family_only'):
        result['cases'][scenario] = trial(model, test_pool, scenario)
    if args.amazon:
        result['amazon_feedback_only'] = {cat:proxy(model,path,cat)
            for path,cat in zip(args.amazon, ('perfume','candle'))}
    report = json.dumps(result, indent=2)+'\n'
    print(report)
    if args.report:
        from pathlib import Path
        Path(args.report).write_text(report)
    if args.save:
        WEIGHTS.write_text(json.dumps(model.weights, indent=2)+'\n')
