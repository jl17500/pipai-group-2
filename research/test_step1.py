import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import step1_products as pipeline


class TestFilter(unittest.TestCase):
    def test_ranking(self):
        items = {i: dict(parent=i, count=1000-i, category="lotion", stars=4.6)
                 for i in range(410)}
        items[411] = dict(parent=411, count=3, category="lotion", stars=5.0)
        selected = pipeline.select(items)
        self.assertEqual(len(selected), 400)
        self.assertEqual(sum(r["pick"] == "popular" for r in selected.values()), 350)
        self.assertNotIn(411, selected)

    def test_local_streams(self):
        with tempfile.TemporaryDirectory() as path:
            raw = Path(path)
            old = next(iter(json.loads((pipeline.ROOT / "catalog" / "listings.json").read_text(encoding="utf8"))))
            def write(name, rows):
                with gzip.open(raw / (name + ".jsonl.gz"), "wt", encoding="utf8") as f:
                    for row in rows:
                        print(json.dumps(row), file=f)
            p = dict(parent_asin="P", title="Lavender Shampoo", rating_number=42,
                     average_rating=4.7, features=["Test"], categories=["Shampoo"])
            write("meta_" + pipeline.SOURCES[0], [p, dict(p, parent_asin=old),
                  dict(p, parent_asin="X", title="Dog shampoo")])
            write("meta_" + pipeline.SOURCES[1], [])
            rows = [dict(parent_asin=parent, asin=scent, user_id="private", timestamp=i,
                         text=f"The scent is {scent} {i}. Good value.")
                    for parent in ["P", old] for scent in ["vanilla", "rose"] for i in range(16)]
            write(pipeline.SOURCES[0], rows[:32])
            write(pipeline.SOURCES[1], [])
            write("All_Beauty", [])
            write("Home_and_Kitchen", rows[32:])
            out = raw / "test"
            cmd = [sys.executable, pipeline.__file__, "--raw-dir", path, "--out", str(out),
                   "--reviews", "--crosscat"]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertIn("smell reviews: 1", result.stdout)
            self.assertIn("star review): 1", result.stdout)
            item = json.loads((out / "candidates.jsonl").read_text())
            self.assertEqual(item["features"], ["Test"])
            self.assertEqual(len(item["evidence"]), 15)
            self.assertEqual({v["asin"] for v in item["evidence"]}, {"vanilla", "rose"})
            flags = [json.loads(line) for line in (out / "variant_checks.jsonl").read_text().splitlines()]
            self.assertEqual({flag["legacy"] for flag in flags if flag["possible_conflict"]}, {True, False})
            self.assertFalse(any("private" in file.read_text() for file in out.iterdir()))
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
