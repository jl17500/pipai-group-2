"""Check the current catalog separately from the December 16 preview replay."""
from collections import Counter
import unittest

from backend.library_api import CATALOG, MATCHER, MIXES, NOTE_LINKS
from model.personalization import ADDITIONS, LABELS, score_for
from model.recommender import top_family
from tools.evaluation.cold_start_audit import scenarios


class Additions(unittest.TestCase):
    def test_source_identity_and_estimates(self):
        scores = MATCHER.scores(next(scenarios()), [])
        self.assertEqual(sum(p["brand"] == "Old Spice" for p in ADDITIONS), 170)
        counts = Counter(p["category"] for p in CATALOG)
        self.assertEqual((counts["wash"], counts["deodorant"]), (166, 177))
        self.assertEqual(len({p["url"] for p in ADDITIONS}), len(ADDITIONS))
        self.assertEqual(len({(p["brand"], p["name"], p["category"]) for p in ADDITIONS}), len(ADDITIONS))
        for row in ADDITIONS:
            pid = row["id"]
            with self.subTest(pid=pid):
                item = MATCHER.items[pid]
                for key in ("url", "image"):
                    self.assertTrue(item[key].startswith("https://"))
                self.assertFalse({"average", "reviewCount", "offers", "imageSource", "audience"} & item.keys())
                self.assertTrue(0.5 <= score_for(item, scores) <= 5)
                if NOTE_LINKS is not None:
                    self.assertIn(pid, NOTE_LINKS)
                if item["category"] == "perfume":
                    self.assertIn(LABELS[pid], {"for men", "for women", "for women and men"})
                    category, weights = MIXES[item["mix"]]
                    self.assertEqual(category, "perfume")
                    self.assertAlmostEqual(sum(weights.values()), 1)
                else:
                    self.assertIn(pid, MATCHER.care)

    def test_expanded_recommendations(self):
        seen = set()
        for quiz in scenarios():
            scores = MATCHER.scores(quiz, [])
            picks = MATCHER.rank(scores, top_family(quiz), quiz["gender"], set())
            ids = [p["product_id"] for p in picks]
            self.assertEqual(len(ids), 5)
            self.assertEqual(len({MATCHER.lines[pid] for pid in ids}), 5)
            seen.update(ids)
        self.assertTrue(seen.intersection(p["id"] for p in ADDITIONS))
