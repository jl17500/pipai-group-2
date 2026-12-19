import csv
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from child_evidence import label
from expand_care import BASE, classify, shortlist
from intake_metadata import compact


class TestIntake(unittest.TestCase):
    def test_filter(self):
        self.assertEqual(classify("Coconut shampoo"), "shampoo")
        self.assertEqual(classify("Tide laundry detergent"), "laundry")
        for title in ["Herbal dog shampoo", "Unscented body lotion", "Shampoo and conditioner"]:
            self.assertIsNone(classify(title))

    def test_preserve_known_parent(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "source.gz"
            dest = Path(folder) / "intake.jsonl"
            with gzip.open(src, "wt") as f:
                for key in ("known", "unknown"):
                    json.dump(dict(title="Other", parent_asin=key, price=100), f, separators=(",", ":"))
                    f.write("\n")
            compact(src, dest, {b"known"})
            product = json.loads(dest.read_text())
            self.assertEqual(product["parent"], "known")
            self.assertNotIn("price", product)

    def test_shrink_and_cap(self):
        candidates = [dict(parent=i, stars=4.1, count=5000) for i in range(7)]
        candidates.extend([dict(parent=7, stars=5, count=3), dict(parent=8, stars=4.9, count=300)])
        selected = shortlist(candidates, 10)
        self.assertEqual(selected[7]["pick"], "high rated")
        self.assertEqual(selected[7]["parent"], 8)
        self.assertLess(selected[-1]["shrunk"], selected[7]["shrunk"])
        with self.assertRaises(ValueError):
            shortlist(candidates, 401)

    def test_polarity(self):
        self.assertEqual(label("I love the scent."), "positive")
        self.assertEqual(label("I hate the smell."), "negative")
        for sentence in ("I love the smell but it ruined my hair.", "I love this packaging.",
                         "My armpits smell great.", "The smell is not bad."):
            self.assertEqual(label(sentence), "")

    def test_approved_items(self):
        with (BASE / "catalog" / "care_sources.csv").open(encoding="utf-8-sig") as stream:
            sources = {p["product_id"]: p for p in csv.DictReader(stream) if p["batch"] == "expansion"}
        care = json.loads((BASE / "catalog" / "care.json").read_text())
        self.assertEqual(len(care), len({p['id'] for p in care}))
        items = {p['id']: p for p in care if p['id'] in sources}
        self.assertEqual(items.keys(), sources.keys())
        self.assertEqual(len(items), 605)
        for key, item in items.items():
            self.assertEqual(sources[key]["product_url"], item["url"])
            self.assertTrue(item["notes"] and item["image"].startswith("https://"))
            self.assertIn(item["family"], {"fresh", "floral", "woody", "sweet"})
            self.assertFalse({"price", "person", "sentence", "user_id"} & item.keys())
            if key.startswith("care-amz-"):
                self.assertEqual(item["url"], "https://www.amazon.com/dp/" + item["amazonParent"])
                self.assertGreaterEqual(item["reviewCount"], 25)
            else:
                self.assertIn("variant=" + sources[key]["variant_id"], item["url"])
