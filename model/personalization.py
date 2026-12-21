"""Online scoring for Scentbook. Keep the generated research exports unchanged."""
from collections import defaultdict
from functools import cached_property, lru_cache
import json
import random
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
CATALOG_DIR = Path(__file__).resolve().parents[1] / "catalog"
ADDITIONS = json.loads((CATALOG_DIR / "additions.json").read_text(encoding="utf8"))
AMAZON_CARE = json.loads((CATALOG_DIR / "amazon_care.json").read_text(encoding="utf8"))
LABELS = {row[0]: row[3] for row in PRODUCTS}
LABELS.update({p["id"]: p["audience"] for p in ADDITIONS if p["category"] == "perfume"})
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
        # Only editorially linked formats share a discovery slot. Keep separate
        # IDs for scores, shelf entries and prices even within the same line.
        self.lines = {pid: p.get("scentGroup", pid) for pid, p in self.items.items()}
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

    @cached_property
    def _v3_order(self):
        # Python's stable sort falls back to this order on an exact tie.
        ids = sorted(self.items)
        random.Random(971).shuffle(ids)
        return [self.items[pid] for pid in ids]

    @staticmethod
    def _v3_keys(candidates, scores, priority, evidence):
        """Compare each prediction with its category's eligible quiz average."""
        quiz = scores[0], {}
        totals, counts = defaultdict(int), defaultdict(int)
        for item in candidates:
            category = item["category"]
            totals[category] += round(100 * score_for(item, quiz))
            counts[category] += 1
        means = {category: total / counts[category] for category, total in totals.items()}

        # Keep the full personal correction. Subtracting an average that
        # includes feedback can cancel a dislike shared across a category.
        bands, preferences = {}, {}
        for item in candidates:
            pid = item["id"]
            difference = round(100 * score_for(item, scores)) - means[item["category"]]
            # Round to 0.03-star bands so close matches can compete on notes.
            bands[pid] = 3 * round(difference / 3) / 100
            preferences[pid] = (priority.get(pid, 0), *evidence.get(pid, (0, 0)))
        return ({}, bands), preferences

    def rank(self, scores, family, gender, exclude, *, count=5, category=None, wildcard=True,
             note_ties=None, favorites=None, lead_evidence=None, blocked=(), priority=None,
             v3_evidence=None):
        """Select a diverse batch. Keep an exploration slot when possible."""
        taken = {self.lines[pid] for pid in exclude if pid in self.lines}
        skip = SKIP_GENDER.get(gender)
        catalog = self._v3_order if v3_evidence is not None else self.items.values()
        candidates = [
            p for p in catalog
            if p["id"] not in blocked and self.lines[p["id"]] not in taken
            and (not category or category == p["category"])
            and (not skip or LABELS.get(p["id"]) != skip)
        ]
        ties = note_ties or {}
        priority = priority or {}
        forecasts = scores
        if v3_evidence is not None:
            scores, priority = self._v3_keys(candidates, forecasts, priority, v3_evidence)
        candidates.sort(key=lambda p: (score_for(p, scores), priority.get(p["id"], 0),
                                       ties.get(p["id"], 0),
                                       TIE_BREAK.get(p["id"], 0)), reverse=True)
        categories, picks = set(), []

        def take(item, wild):
            taken.add(self.lines[item["id"]])
            categories.add(item["category"])
            picks.append(dict(product_id=item["id"], wildcard=wild, predicted_rating=score_for(item, scores)))

        for distinct in (True, False):
            for p in candidates:
                if len(picks) >= count - int(wildcard):
                    break
                if self.lines[p["id"]] in taken or (distinct and p["category"] in categories):
                    continue
                take(p, False)
        picks.sort(key=lambda p: p["predicted_rating"], reverse=True)
        if wildcard:
            remaining = [p for p in candidates if self.lines[p["id"]] not in taken]
            wild = next((p for p in remaining if p["family"] != family), None)
            if wild:
                take(wild, True)
            elif remaining:
                take(remaining[0], False)
        if favorites and count == 5 and wildcard and not category and len(picks) == 5:
            self._refine_fourth(picks, candidates, scores, ties, favorites, taken)
        if lead_evidence and count == 5 and wildcard and not category and len(picks) == 5:
            from .selection import refine_matches
            refine_matches(self, picks, scores, candidates, ties, lead_evidence)
        if v3_evidence is not None:
            # The selector and its refinements used relative scores. Store only forecasts.
            for pick in picks:
                pick["predicted_rating"] = score_for(self.items[pick["product_id"]], forecasts)
        return picks

    def _refine_fourth(self, picks, candidates, scores, ties, favorites, taken):
        """Only a stronger favorite match may displace the fourth pick.

        Candidates are already sorted by stars, quiz fit and the usual fallback.
        Reserve all five original lines, including the wildcard, during selection.
        """
        fourth = picks[3]
        original = fourth["product_id"]
        reserved = {self.items[p["product_id"]]["category"] for p in picks[:3]}
        if len(reserved) < 3 or self.items[original]["category"] in reserved:
            return
        # Integer hundredths avoid floating point errors at exactly four points.
        cutoff = round(fourth["predicted_rating"] * 100) - 20
        old_count, old_weight = favorites.get(original, (0, 0))
        best_count = old_count
        for item in candidates:
            stars = score_for(item, scores)
            if round(stars * 100) < cutoff:
                break
            pid = item["id"]
            if self.lines[pid] in taken or item["category"] in reserved:
                continue
            count, weight = favorites.get(pid, (0, 0))
            if count <= best_count or weight <= old_weight:
                continue
            # Don't trade away the rest of the person's preferences.
            if ties.get(pid, 0) <= max(0, ties.get(original, 0)):
                continue
            picks[3] = dict(product_id=pid, wildcard=False, predicted_rating=stars)
            best_count = count


def score_for(item, scores):
    base, personal = scores
    return personal.get(item["id"], base.get(item["id"], base.get(item.get("mix"))))
