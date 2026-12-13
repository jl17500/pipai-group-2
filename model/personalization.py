"""Online scoring for Scentbook. Keep the generated research exports unchanged."""
from collections import defaultdict
from functools import lru_cache
import json
from pathlib import Path
from statistics import mean

from .feedback import HISTORY_LIMIT, affinity, estimate, features
from .recommender import PRODUCTS, SKIP_GENDER
from .survey_model import FAMILIES, VERSION, person_features, predict_rating

SHARED = json.loads(Path(__file__).with_name("shared.json").read_text())
POLICY = VERSION + "+transfer-ridge-1"
# The care catalog has editorial note tags, not fitted category coefficients.
NOTE_FAMILY = {
    note: family
    for family, words in {
        "fresh": "bergamot citrus aromatic mint herbal eucalyptus green grapefruit cucumber neroli basil lavender ginger lemon yuzu lime orange citron cypress rosemary juniper sage water linen tea musky pear",
        "floral": "rose jasmine violet gardenia hibiscus orchid freesia geranium tuberose tulips peony lilac iris chamomile wildflowers",
        "woody": "sandalwood vetiver leather hinoki wood cedar smoky oud patchouli earthy pine oak driftwood incense teak",
        "sweet": "vanilla amber coconut fruity pistachio caramel honey plum rum strawberry warm almond apple apricot berry cassis cocoa guava kiwi lychee mango marshmallow peach pineapple sugar watermelon",
    }.items()
    for note in [family, *words.split()]
}
NOTE_FAMILY.update({
    "sea salt": "fresh", "green tea": "fresh", "tea tree": "fresh",
    "lemon verbena": "fresh", "blood orange": "fresh", "clean breeze": "fresh",
    "cherry blossom": "floral", "white flower": "floral", "ylang ylang": "floral",
    "rose water": "floral", "rose hips": "floral", "orange blossom": "floral",
    "evergreen cypress": "woody", "balsam fir": "woody", "palo santo": "woody",
    "dragon fruit": "sweet", "cocoa butter": "sweet", "sweet rice milk": "sweet",
})
LABELS = {row[0]: row[3] for row in PRODUCTS}
TIE_BREAK = {row[0]: row[-1] for row in PRODUCTS}


def care_mix(item):
    """Project the editorial family and note tags into the v2 input space."""
    families = [item["family"]] + [NOTE_FAMILY[n] for n in item["notes"] if n in NOTE_FAMILY]
    return {f: families.count(f) / len(families) for f in FAMILIES}


def clipped(stars):
    return round(min(5.0, max(0.5, stars)), 2)


class Matcher:
    def __init__(self, catalog, mixes, model=SHARED):
        self.model = model
        self.centers = model["centers"]
        self.default_center = mean(self.centers.values())
        self.items = {p["id"]: p for p in catalog}
        self.mixes = mixes
        self.care = {p["id"]: care_mix(p) for p in catalog if "mix" not in p}
        self.tags = {pid: frozenset(item["notes"]) for pid, item in self.items.items()}
        self.index = defaultdict(set)
        for pid, tags in self.tags.items():
            for note in tags:
                self.index[note].add(pid)

    @lru_cache(maxsize=256)
    def neighbors(self, pid):
        """Cache catalog similarity only. No ratings or profile IDs are shared."""
        source = self.items[pid]
        tags = self.tags[pid]
        candidates = set().union(*(self.index[t] for t in tags))
        candidates.discard(pid)  # A rating must never predict itself.
        weights = {}
        for other in candidates:
            weight = affinity(tags, self.tags[other])
            same = self.items[other]["category"] == source["category"]
            weights[other] = weight * (1.0 if same else 0.4)
        return weights

    def scores(self, answers, ratings):
        """Return compact quiz priors and per-product overrides. Most recent ratings first."""
        base = {}
        if answers:
            person = person_features(answers)
            for key, (category, shares) in self.mixes.items():
                base[key] = clipped(predict_rating(person, category, shares))
            for pid, shares in self.care.items():
                # Transfer shared quiz coefficients without pretending shampoo is
                # either source category. Average their two category offsets.
                base[pid] = clipped(mean(predict_rating(person, c, shares) for c in self.centers))

        history = {r["id"]: r["stars"] for r in ratings[:HISTORY_LIMIT] if r["id"] in self.items}
        total, mass = defaultdict(float), defaultdict(float)
        for source, stars in history.items():
            for pid, weight in self.neighbors(source).items():
                total[pid] += weight * stars
                mass[pid] += weight

        personal = {}
        star_sum = sum(history.values())
        for pid, weight in mass.items():
            if not base and weight < 0.1:
                continue
            item = self.items[pid]
            center = self.centers.get(item["category"], self.default_center)
            x = features(center, self.model["effects"].get(pid, 0),
                         star_sum - history.get(pid, 0), len(history) - int(pid in history),
                         total[pid], weight)
            delta = estimate(self.model["weights"], x)
            if base:
                # Preserve quiz preferences. Damp the correction for tenuous
                # overlaps, especially when extrapolating across categories.
                prior = base[item.get("mix", pid)]
                personal[pid] = clipped(prior + delta * min(1, weight))
            else:
                personal[pid] = clipped(center + delta)
        return base, personal

    def rank(self, scores, family, gender, exclude, *, count=5, category=None, wildcard=True):
        """Select a diverse batch. Keep an exploration slot when possible."""
        excluded = set(exclude)
        skip = SKIP_GENDER.get(gender)
        candidates = [
            p for pid, p in self.items.items()
            if pid not in excluded and (not category or category == p["category"])
            and (not skip or LABELS.get(pid) != skip)
        ]
        candidates.sort(key=lambda p: (score_for(p, scores), TIE_BREAK.get(p["id"], 0)), reverse=True)
        taken, categories, picks = set(), set(), []

        def take(item, wild):
            taken.add(item["id"])
            categories.add(item["category"])
            picks.append(dict(product_id=item["id"], wildcard=wild, predicted_rating=score_for(item, scores)))

        for distinct in (True, False):
            for p in candidates:
                if len(picks) >= count - int(wildcard):
                    break
                if p["id"] in taken or (distinct and p["category"] in categories):
                    continue
                take(p, False)
        picks.sort(key=lambda p: p["predicted_rating"], reverse=True)
        if wildcard:
            remaining = [p for p in candidates if p["id"] not in taken]
            wild = next((p for p in remaining if p["family"] != family), None)
            if wild:
                take(wild, True)
            elif remaining:
                take(remaining[0], False)
        return picks


def score_for(item, scores):
    base, personal = scores
    return personal.get(item["id"], base.get(item.get("mix", item["id"])))
