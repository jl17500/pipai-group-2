"""Compare the fourth-pick experiment with the current lead rule held fixed."""
import json

from tools.evaluation.cold_start_audit import scenarios, exposure
from backend.library_api import MATCHER, NOTE_LINKS, PROMOTION_LINKS
from model.cold_start import favorite_evidence, tie_scores
from model.recommender import top_family
from model.personalization import score_for


def compare():
    standard, experiment = [], []
    for quiz in scenarios():
        scores = MATCHER.scores(quiz, [])
        ties = tie_scores(NOTE_LINKS, quiz)
        evidence = favorite_evidence(PROMOTION_LINKS, quiz)
        for batches, fourth in [(standard, None), (experiment, evidence)]:
            picks = MATCHER.rank(scores, top_family(quiz), quiz['gender'], (),
                                 note_ties=ties, lead_evidence=evidence, favorites=fourth)
            assert len({MATCHER.lines[p['product_id']] for p in picks}) == 5
            for pick in picks:
                item = MATCHER.items[pick['product_id']]
                assert pick['predicted_rating'] == score_for(item, scores)
            batches.append(picks)

    return dict(n=len(standard), standard=exposure(standard), fourth=exposure(experiment),
                changed=sum(x != y for x, y in zip(standard, experiment)),
                first_changed=sum(x[0] != y[0] for x, y in zip(standard, experiment)))


if __name__ == '__main__':
    print(json.dumps(compare(), indent=2))
