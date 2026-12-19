"""Exercise every first-session ranking with optional preferences left blank.

Run with python -m tools.evaluation.quiz_coverage in the default pilot environment. No writes,
accounts, invented ratings or remote services.
"""
from collections import Counter
from itertools import permutations, product
import json
import os

from app import app
from backend.library_api import CATEGORIES, MATCHER, NOTE_LINKS, PREFERENCES, PROMOTION_LINKS, RANKING_POLICY
from model.cold_start import favorite_evidence, tie_scores
from model.personalization import score_for
from model.quiz_preferences import RANKS
from model.recommender import top_family


def audit():
    orders = list(permutations(range(1, 5)))
    first, slots, lists = Counter(), Counter(), set()
    high = perfect = 0
    use_lead = os.getenv("SCENTBOOK_LEAD", "1") == "1"
    use_fourth = app.config["FAVORITE_FOURTH"]
    for grids in product(orders, repeat=3):
        payload = dict(zip(RANKS, sum(grids, ()), strict=True))
        payload['preferences'] = dict(mode='rank', lean=None, avoid={}, strength='any')
        answers = PREFERENCES.parse(payload)
        scores = MATCHER.scores(answers, [])
        ties = tie_scores(NOTE_LINKS, answers) if NOTE_LINKS is not None else None
        evidence = favorite_evidence(PROMOTION_LINKS, answers) if PROMOTION_LINKS else None
        picks = MATCHER.rank(scores, top_family(answers), answers['gender'], (),
                             note_ties=ties, lead_evidence=evidence if use_lead else None,
                             favorites=evidence if use_fourth else None)
        ids = tuple(p['product_id'] for p in picks)
        if len(ids) != 5 or len(set(ids)) != 5:
            raise ValueError(f"Invalid first batch for {grids}: {ids}")
        for pick in picks:
            pid, stars = pick['product_id'], pick['predicted_rating']
            if not 0.5 <= stars <= 5 or stars != score_for(MATCHER.items[pid], scores):
                raise ValueError(f"Inconsistent forecast for {grids}: {pick}")
            high += stars >= 4.48
            perfect += stars >= 4.98
        first[ids[0]] += 1
        slots.update(ids)
        lists.add(ids)
    return dict(policy=RANKING_POLICY, lead=use_lead, fourth=use_fourth, complete_rankings=first.total(),
                distinct_lists=len(lists), distinct_first=len(first), distinct_picks=len(slots),
                most_common_first=first.most_common(5), total_slots=slots.total(),
                displayed_90_plus=high, displayed_100=perfect,
                category_slots={c: sum(n for k, n in slots.items() if CATEGORIES[k] == c)
                                for c in sorted(set(CATEGORIES.values()))})


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
