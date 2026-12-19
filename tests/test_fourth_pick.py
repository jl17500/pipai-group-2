"""Focused checks for the fourth-pick ranking policy."""
import unittest

from tools.evaluation.cold_start_audit import scenarios
from backend.library_api import CATALOG, MIXES
from model.cold_start import favorite_evidence, load_links, promotion_links, tie_scores
from model.personalization import Matcher
from model.recommender import top_family


class FourthPick(unittest.TestCase):
    def setUp(self):
        categories = ["perfume", "oil", "lotion", "wash", "candle", "perfume"]
        rows = [dict(id=str(i), category=cat, notes=["coconut"], family="sweet" if i != 5 else "woody")
                for i, cat in enumerate(categories)]
        self.matcher = Matcher(rows, {})
        self.scores = dict(zip(self.matcher.items, [4.9, 4.8, 4.7, 4.52, 4.32, 4.6]))
        self.ties = {"3": .35, "4": .45, "5": .6}
        self.favorites = {"3": (1, .7), "4": (2, 1.3), "5": (3, 2.1)}

    def picks(self, *, enabled=True, exclude=(), **options):
        return self.matcher.rank((self.scores, {}), "sweet", "Prefer not to say", exclude,
                                 note_ties=self.ties, favorites=self.favorites if enabled else None, **options)

    def test_inclusive_boundary_and_protected_slots(self):
        previous = self.picks(enabled=False)
        new = self.picks()
        self.assertEqual(previous[3]["product_id"], "3")
        self.assertEqual(new[:3], previous[:3])
        self.assertEqual(new[4], previous[4])
        self.assertTrue(new[4]["wildcard"])
        self.assertEqual(new[3], dict(product_id="4", predicted_rating=4.32, wildcard=False))
        self.scores["4"] = 4.31
        self.assertEqual(self.picks(), previous)

    def test_needs_more_favorites_more_support_and_stronger_overall_fit(self):
        for hits, weight, fit in [(1, .8, .5), (2, .7, .5), (2, 1.3, .34), (2, 1.3, .35)]:
            with self.subTest(hits=hits, weight=weight, fit=fit):
                self.favorites["4"] = (hits, weight)
                self.ties["4"] = fit
                self.assertEqual(self.picks(), self.picks(enabled=False))
        self.favorites.clear()
        self.assertEqual(self.picks(), self.picks(enabled=False))

    def test_exclusions_categories_swaps_and_repeated_lines(self):
        self.assertEqual(self.picks(exclude=["4"]), self.picks(enabled=False, exclude=["4"]))
        self.assertEqual(self.picks(count=1, category="wash", wildcard=False)[0]["product_id"], "3")
        self.matcher.items["4"]["category"] = "oil"
        self.assertEqual(self.picks(), self.picks(enabled=False))
        self.matcher.items["4"]["category"] = "shampoo"
        self.assertEqual(self.picks()[3]["product_id"], "4")
        self.matcher.lines["4"] = self.matcher.lines["0"]
        self.assertEqual(self.picks(), self.picks(enabled=False))

    def test_weak_associations_and_assortments_do_not_qualify(self):
        answers = list(scenarios())[3]
        links = {pid: {"coconut": .65, "vanilla_tonka": .65, "spring_garden": .3, "bakery": .7}
                 for pid in "abc"}
        catalog = [dict(id=pid, name=name) for pid, name in zip("abc", [
            "Milk candle", "Six piece candle set", "Odor Eliminating Candle"])]
        self.assertEqual(favorite_evidence(promotion_links(links, catalog), answers), {"a": (2, 1.3)})

    def test_real_coconut_vanilla_example_and_paging(self):
        answers = list(scenarios())[3]
        # Preserve the original regression fixture. The expanded catalog has
        # closer coconut/vanilla matches, so this exact swap no longer triggers.
        prior = [p for p in CATALOG if not p['id'].startswith(('care-fe', 'care-amz-'))]
        matcher = Matcher(prior, MIXES)
        links = load_links("catalog", prior)
        favorites = favorite_evidence(promotion_links(links, prior), answers)
        ties = tie_scores(links, answers)
        seen = set()
        for batch in range(3):
            args = (matcher.scores(answers, []), top_family(answers), answers["gender"], seen)
            old = matcher.rank(*args, note_ties=ties)
            new = matcher.rank(*args, note_ties=ties, favorites=favorites)
            if not batch:
                self.assertEqual(matcher.items[old[3]["product_id"]]["name"], "Replenish Body Wash")
                self.assertEqual(new[3]["product_id"], "B000MGVQ4Q")
                self.assertEqual(new[3]["predicted_rating"], 4.35)
            self.assertEqual(old[:3] + old[4:], new[:3] + new[4:])
            self.assertEqual(len({matcher.items[p["product_id"]]["category"] for p in new[:4]}), 4)
            seen.update(p["product_id"] for p in new)
            self.assertEqual(len({matcher.lines[pid] for pid in seen}), (batch + 1) * 5)
