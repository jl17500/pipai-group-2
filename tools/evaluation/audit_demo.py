"""Compare preview policies on the same 288 synthetic quiz responses. No database."""
from collections import Counter
from statistics import mean
import json
from tools.evaluation.cold_start_audit import scenarios
from backend.library_api import MATCHER, NOTE_LINKS, PROMOTION_LINKS
from model.cold_start import favorite_evidence, tie_scores
from model.recommender import top_family


def summary(results):
    first = Counter(row[0]['product_id'] for row, _ in results)
    def priced(pid):
        return bool(MATCHER.items[pid].get('offers'))
    def comparable(pid):
        offers = MATCHER.items[pid].get('offers', [])
        return len({(o["size"], o["store"]) for o in offers}) > len({o["size"] for o in offers})
    return dict(distinct_first=len(first), top_ten=sum(n for _, n in first.most_common(10)),
                most_common_first=first.most_common(1)[0], first_price=sum(n for p,n in first.items() if priced(p)),
                first_favorites=round(mean(f.get(r[0]['product_id'], (0,0))[0] for r,f in results),3),
                first_stars=round(mean(r[0]['predicted_rating'] for r,_ in results),4),
                any_price=sum(any(priced(p['product_id']) for p in r) for r,_ in results),
                any_comparison=sum(any(comparable(p['product_id']) for p in r) for r,_ in results))


def audit():
    before, after = [], []
    for quiz in scenarios():
        scores = MATCHER.scores(quiz, [])
        ties = tie_scores(NOTE_LINKS, quiz)
        evidence = favorite_evidence(PROMOTION_LINKS, quiz)
        for target, lead in [(before,None),(after,evidence)]:
            picks = MATCHER.rank(scores, top_family(quiz), quiz['gender'], [],
                                 note_ties=ties, favorites=evidence, lead_evidence=lead)
            target.append((picks,evidence))
        a, b = before[-1][0], after[-1][0]
        assert a[1:] == b[1:]
        assert a[0]['predicted_rating'] - b[0]['predicted_rating'] <= .100001
        assert len({MATCHER.lines[p['product_id']] for p in b}) == 5
    return dict(profiles=len(after), original_order=summary(before), new_order=summary(after),
                first_picks=Counter(r[0]['product_id'] for r,_ in after).most_common())


if __name__ == "__main__":
    print(json.dumps(audit(),indent=2))
