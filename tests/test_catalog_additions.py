"""Check the current catalog separately from the December 16 preview replay."""
from collections import Counter
import unittest

from backend.library_api import CATALOG, MATCHER, MIXES, NOTE_LINKS
from model.personalization import ADDITIONS, AMAZON_CARE, LABELS, score_for
from model.recommender import top_family
from tools.evaluation.cold_start_audit import scenarios


class Additions(unittest.TestCase):
    def test_source_identity_and_estimates(self):
        scores = MATCHER.scores(next(scenarios()), [])
        self.assertEqual(sum(p["brand"] == "Old Spice" for p in ADDITIONS), 170)
        counts = Counter(p["category"] for p in CATALOG)
        self.assertEqual((counts["wash"], counts["deodorant"]), (491, 485))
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

    def test_amazon_care_batch(self):
        counts = Counter(p["category"] for p in CATALOG)
        self.assertEqual((len(CATALOG), counts["shampoo"], counts["laundry"]), (8236, 483, 388))
        self.assertEqual(len(AMAZON_CARE), 3877)
        self.assertEqual(len({p["amazonParent"] for p in AMAZON_CARE}), len(AMAZON_CARE))
        scores = MATCHER.scores(next(scenarios()), [])
        for p in AMAZON_CARE:
            pid, parent = p["id"], p["amazonParent"]
            with self.subTest(product=pid):
                self.assertEqual(pid, "care-amz-" + parent)
                self.assertEqual(p["url"], "https://www.amazon.com/dp/" + parent)
                if parent == "B000Y16BEE":
                    self.assertEqual(p["image"], "https://mcprod.ecom.clxdtc.com/media/catalog/product/j/p/"
                                     "jpg_high_res_original-bee-us-mama-jar_belly-butter-front-top-v2-792850010307_214217-020.jpg")
                else:
                    self.assertTrue(p["image"].startswith("https://m.media-amazon.com/images/I/"))
                self.assertTrue(p["notes"] and all(p["notes"]))
                self.assertIn(p["family"], ("fresh", "woody", "floral", "sweet"))
                self.assertIsInstance(p["reviewCount"], int)
                self.assertTrue(0 < p["average"] <= 5 and p["reviewCount"] > 0)
                self.assertNotIn("offers", p)
                self.assertTrue(0.5 <= score_for(p, scores) <= 5)

    def test_distinct_products_no_longer_share_ad_or_accessory_images(self):
        photos = {p["amazonParent"]: p["image"] for p in AMAZON_CARE}
        for left, right in (
            ("B00BVX5W80", "B00DFQDY18"),  # P&J Snickerdoodle and Eucalyptus
            ("B0BR8L3H7V", "B005PF6X1A"),  # Eclectic Lady Grape and Honeysuckle
            ("B08R5KCZR8", "B00BIWZ5D6"),  # Live Clean conditioner and body wash
        ):
            with self.subTest(left=left, right=right):
                self.assertNotEqual(photos[left], photos[right])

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
