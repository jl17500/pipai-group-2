"""Choose between closely scored products without changing their forecasts."""
from math import log10


def refine_matches(matcher, picks, scores, candidates, ties, evidence):
    """Reconsider the lead pick within its own category. Keep all other slots."""
    from .personalization import score_for

    original = picks[0]
    pid = original['product_id']
    category = matcher.items[pid]['category']
    reserved = {matcher.lines[r['product_id']] for r in picks[1:]}
    floor = max(round(original['predicted_rating']*100)-10, round(picks[1]['predicted_rating']*100))

    def priority(item, stars):
        # These are ranking weights, not extra points on the displayed match.
        # Review volume is a bounded familiarity proxy, never a scent rating.
        key = item['id']
        support = min(1., log10(1 + item.get('reviewCount', 0))/3)
        strength = evidence.get(key, (0, 0))[1]
        return stars + .09*ties.get(key, 0.) + .027*strength + .018*support

    best = priority(matcher.items[pid], original['predicted_rating'])
    for item in candidates:
        stars = score_for(item, scores)
        if round(stars*100) < floor:
            break
        key = item['id']
        if item['category'] != category or matcher.lines[key] in reserved or key not in evidence:
            continue
        # A less highly predicted product must have stronger quiz evidence.
        if stars < original['predicted_rating'] and (
            evidence[key][1] <= evidence.get(pid, (0, 0))[1] or ties.get(key, 0.) <= 0
        ):
            continue
        value = priority(item, stars)
        if value > best:
            best = value
            picks[0] = dict(product_id=key, predicted_rating=stars, wildcard=False)
