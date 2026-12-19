"""Mechanical quiz comparison using fixed rankings, no synthetic ground-truth labels."""
from collections import Counter
import json
from statistics import mean

from tools.evaluation.cold_start_audit import scenarios
from backend.library_api import CATALOG, MATCHER, NOTE_LINKS, PREFERENCES, PROMOTION_LINKS
from model.cold_start import favorite_evidence, tie_scores
from model.quiz_preferences import RANKS, tied_families
from model.recommender import top_family
from model.survey_model import ABOUT_YOU, COEF


def compare():
    counts = Counter()
    score_delta = []
    for original in scenarios():
        prefs = dict(mode="rank", lean=None, avoid={}, strength="any")
        short = PREFERENCES.parse(dict({k: original[k] for k in RANKS}, preferences=prefs))
        scores = MATCHER.scores(short, [])
        old = MATCHER.scores(original, [])
        links = tie_scores(NOTE_LINKS, original) if NOTE_LINKS else {}
        evidence = favorite_evidence(PROMOTION_LINKS, original)
        def pick(p, values=scores):
            return [x["product_id"] for x in MATCHER.rank(
                values, p["lean"] or top_family(original), original["gender"], (),
                note_ties=links, favorites=evidence, lead_evidence=evidence,
                blocked=PREFERENCES.excluded(p), priority=PREFERENCES.priority(p))]
        first = pick(prefs)
        counts["quizzes"] += 1
        counts["identical_reference_scores"] += scores == old
        counts["identical_reference_picks"] += first == pick(prefs, old)
        ties = tied_families(short)
        if len(ties) > 1:
            counts['optional_tie'] += 1
            alternate = dict(prefs, lean=ties[-1])
            counts["changed_after_tie_choice"] += first != pick(alternate)
        # Adversarial check: refuse a known tag on a proposed pick for that category only.
        for pid in first:
            scope = MATCHER.items[pid]["category"]
            tag = next((tag for (cat, tag), ids in PREFERENCES.tags.items()
                        if cat == scope and pid in ids), None)
            if not tag:
                continue
            rule = dict(prefs, avoid={scope: [tag]})
            new = pick(rule)
            counts["targeted_skips"] += 1
            counts["violations"] += bool(set(new) & PREFERENCES.excluded(rule))
            counts["full_replacements"] += len(new) == len(set(new)) == 5
            counts["unrelated_exclusions"] += any(MATCHER.items[x]["category"] != scope
                                                  for x in PREFERENCES.excluded(rule))
            break
        # Compare a different valid legacy profile while holding audience constant.
        other = dict(original, employment="Professional", age_range="18-20", wear_frequency="Never")
        alt_scores = MATCHER.scores(other, [])
        counts['changed_vs_other_demo'] += first != pick(prefs, alt_scores)
        score_delta.append(mean(abs(x-alt_scores[0][key]) for key, x in scores[0].items()))
    spans = {}
    for name in ('age_range', 'employment', 'wear_frequency'):
        offsets = [COEF.get(name+'='+v, 0.) for v in ABOUT_YOU[name]]
        spans[name] = round(max(offsets)-min(offsets), 5)
    return dict(counts=counts, raw_star_span=spans, products=len(CATALOG),
                other_demo_mean_abs_shift=round(mean(score_delta),5),
                strong_claims=len(PREFERENCES.strong))


if __name__ == '__main__':
    print(json.dumps(compare(), indent=2))
