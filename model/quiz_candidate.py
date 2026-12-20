"""Opt-in synthetic model. Only the training command needs NumPy."""
import json
from pathlib import Path

from .cold_start import build, cue_links
from .feedback import HISTORY_LIMIT, affinity
from .personalization import Matcher, clipped
from .survey_model import FAMILIES, GRIDS, person_features

WEIGHTS = Path(__file__).with_name('quiz_candidate.json')
OPTIONS = {choice: (grid, family) for grid, choices in GRIDS.items()
           for choice, family in zip(choices, FAMILIES)}


def signals(answers):
    person = person_features(answers)
    family = {f: person['pref_' + f] for f in FAMILIES}
    # Credit the particular quiz choice above/below its family average.
    specific = {o: person[f'q_{g}_{o}'] - 1.5 - family[f] for o, (g, f) in OPTIONS.items()}
    return family, specific


def dot(weights, values):
    return sum(a*b for a, b in zip(weights, values, strict=True))


class QuizCandidate(Matcher):
    def __init__(self, catalog, mixes, weights=None):
        super().__init__(catalog, mixes)
        self.weights = json.loads(WEIGHTS.read_text()) if weights is None else weights
        self.links = {pid: cue_links(fp) for pid, fp in build(catalog).items()}
        self.shares = {pid: mixes[p['mix']][1] if 'mix' in p else self.care[pid]
                       for pid, p in self.items.items()}

    def inputs(self, pid, signal):
        family, specific = signal
        links = self.links[pid]
        return (1., sum(x*family[k] for k, x in self.shares[pid].items()),
                sum(x*specific[o] for o, x in links.items()) / max(1., sum(links.values())))

    def feedback(self, pid, errors):
        """Separate general rating style, category and shared notes. Exclude self."""
        cat = self.items[pid]['category']
        categories = set()
        sums, mass = [0.]*4, [0.]*4
        for other, err in errors.items():
            if other == pid:
                continue
            categories.add(self.items[other]['category'])
            same = self.items[other]['category'] == cat
            overlap = affinity(self.tags[pid], self.tags[other])
            for i, weight in ((0, 1), (1, int(same)), (2 if same else 3, overlap)):
                sums[i] += weight * err
                mass[i] += weight
        # A single bad shampoo cannot lower every unrelated product. Require
        # multiple categories before inferring a general rating tendency.
        if mass[0] < 3 or len(categories) < 2:
            sums[0] = 0.
        if mass[1] < 2:
            sums[1] = 0.
        return [s/(m+k) for s, m, k in zip(sums, mass, (3., 2., 1., 2.))]

    def scores(self, answers, ratings, *, target=None):
        if not answers:
            return super().scores(None, ratings)
        signal = signals(answers)
        # A background comparison needs only the rated product and its history.
        history = {}
        for r in ratings:
            pid = r['id']
            if pid in self.items and r.get('stars') is not None:
                history.setdefault(pid, r['stars'])
            if len(history) == HISTORY_LIMIT:
                break
        products = self.items if target is None else (target,)

        def compute_prior(pid):
            return clipped(dot(self.weights['prior'], self.inputs(pid, signal)))

        base = {pid: compute_prior(pid) for pid in products}
        errors = {pid: stars - (base[pid] if pid in base else compute_prior(pid))
                  for pid, stars in history.items()}
        if not errors:
            return base, {}
        updated = {}
        for pid, prior in base.items():
            value = clipped(prior + dot(self.weights['feedback'], self.feedback(pid, errors)))
            if value != prior:
                updated[pid] = value
        return base, updated
