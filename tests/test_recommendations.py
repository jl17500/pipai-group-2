"""Deterministic selection checks. These profiles do not measure real-user accuracy."""
from collections import defaultdict
from itertools import permutations
import unittest

from backend.library_api import MATCHER
from model.personalization import score_for
from model.recommender import top_family
from model.survey_model import ABOUT_YOU, GRIDS


def answers(order, gender):
    result = {key: choices[0] for key, choices in ABOUT_YOU.items()}
    result["gender"] = gender
    for grid, options in GRIDS.items():
        result.update({f"{grid}_{option}": rank for option, rank in zip(options, order)})
    return result


class Discovery(unittest.TestCase):
    def test_catalog_lines(self):
        lines = defaultdict(list)
        for product in MATCHER.items.values():
            if "scentGroup" in product:
                lines[product["scentGroup"]].append(product)
        self.assertIn("native-citrus-herbal-musk", lines)
        for key, items in lines.items():
            with self.subTest(line=key):
                self.assertNotIn(key, MATCHER.items)
                self.assertGreater(len(items), 1)
                self.assertEqual(len({p["brand"] for p in items}), 1)
                self.assertTrue(set.intersection(*(set(p["notes"]) for p in items)))

    def test_first_three_batches(self):
        for gender in ABOUT_YOU["gender"]:
            for order in permutations(range(1, 5)):
                with self.subTest(gender=gender, order=order):
                    quiz = answers(order, gender)
                    scores = MATCHER.scores(quiz, [])
                    family = top_family(quiz)
                    seen = set()
                    for batch in range(3):
                        picks = MATCHER.rank(scores, family, gender, seen)
                        self.assertEqual(len(picks), 5)
                        self.assertTrue(picks[-1]["wildcard"])
                        items = [MATCHER.items[r["product_id"]] for r in picks]
                        self.assertNotEqual(items[-1]["family"], family)
                        self.assertEqual(len({p["category"] for p in items[:4]}), 4)
                        for p, r in zip(items, picks):
                            self.assertEqual(r["predicted_rating"], score_for(p, scores))
                            seen.add(p["id"])
                        self.assertEqual(len({MATCHER.lines[pid] for pid in seen}), (batch + 1) * 5)

    def test_feedback_changes_an_unseen_prediction_and_excludes_siblings(self):
        quiz = answers(range(1, 5), "Female")
        source = next(pid for pid, group in MATCHER.lines.items() if group == "native-citrus-herbal-musk"
                      and MATCHER.items[pid]["category"] == "shampoo")
        target = next(p for p in MATCHER.items.values() if p["name"] == "Herbal Musk Shampoo Bar")
        predictions = []
        for stars in (1, 5):
            scores = MATCHER.scores(quiz, [{"id": source, "stars": stars}])
            predictions.append(score_for(target, scores))
            picks = MATCHER.rank(scores, top_family(quiz), quiz["gender"], [source],
                                 category="conditioner", count=1, wildcard=False)
            self.assertEqual(len(picks), 1)
            self.assertNotEqual(MATCHER.lines[picks[0]["product_id"]], MATCHER.lines[source])
        self.assertGreater(predictions[1], predictions[0])
