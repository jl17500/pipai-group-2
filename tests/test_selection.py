"""Regression checks for lead selection and the profile summary."""
from types import SimpleNamespace
from unittest import TestCase

from backend.library_api import profile_families
from model.selection import refine_matches
from model.survey_model import GRIDS


class SelectionTest(TestCase):
    def choose(self, stars=4.45, category="perfume", line="new", weight=2, price=None):
        items = {key: dict(id=key, category="perfume") for key in ("old", "second", "new")}
        items["new"].update(category=category, offers=[{"price": price}] if price else [])
        matcher = SimpleNamespace(items=items, lines=dict(old="old", second="second", new=line))
        picks = [dict(product_id="old", predicted_rating=4.5), dict(product_id="second", predicted_rating=4.41)]
        scores = ({"new": 4.8}, {"new": stars})
        refine_matches(matcher, picks, scores, [items["new"]], {"new": .8},
                       {"old": (1, .5), "new": (2, weight)})
        self.assertEqual(picks[1]["product_id"], "second")
        self.assertEqual(scores[1]["new"], stars)
        return picks[0]["product_id"]

    def test_stronger_evidence_can_win_without_using_price(self):
        for price in (None, 1, 999):
            self.assertEqual(self.choose(price=price), "new")
        self.assertEqual(self.choose(weight=.5), "old")

    def test_respect_category_lines_score_gap_and_second_place(self):
        self.assertEqual(self.choose(category="candle"), "old")
        self.assertEqual(self.choose(line="second"), "old")
        self.assertEqual(self.choose(stars=4.39, weight=3), "old")
        self.assertEqual(self.choose(stars=4.40, weight=3), "old")

    def test_profile_only_includes_a_consistent_second_family(self):
        def families(orders):
            return profile_families(dict(gender="Prefer not to say", age_range="21-24",
                                         employment="Student", wear_frequency="Everyday") |
                                    {f"{grid}_{choice}": rank
                                     for (grid, options), order in zip(GRIDS.items(), orders)
                                     for choice, rank in zip(options, order)})
        self.assertEqual(families([[1, 2, 3, 4]] * 3), ["fresh", "floral"])
        self.assertEqual(families([[1, 2, 3, 4], [1, 3, 2, 4], [1, 3, 4, 2]]), ["fresh"])
