"""Variant keys must distinguish weight, volume, formats and refills."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.catalog.normalize_sizes import audit, normalize
from tools.catalog.record_prices import merge


class SizeTest(unittest.TestCase):
    def test_variants(self):
        for raw, expected in [
            ("8 fl.oz.", "8 fl oz"), ("3.0 floz", "3 fl oz"), ("8OZ", "8 oz"),
            (".45 fl oz", "0.45 fl oz"), ("1 Liter Refill", "1 liter Refill"),
            ("Refill (240ml)", "240 ml Refill"), ("8 fl oz Duo", "8 fl oz Duo"),
            ("gallon", "1 gallon"), ("Standard", ""), ("75 G", "75 g"),
        ]:
            self.assertEqual(normalize(raw), (expected, None))
        self.assertEqual(normalize("Dab-On"), ("Dab-On", "Dab-On"))
        self.assertEqual(normalize("Roll-On · 2.6oz"), ("Roll-On · 2.6 oz", "Roll-On"))
        self.assertEqual(normalize("15 ML", "Spray"), ("Spray · 15 ml", "Spray"))

    def test_repeated_run_and_existing_csv(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            file = Path(tmp) / "offers.json"
            original = dict(size="50 ML", store="Example", url="https://example.com",
                            price=30, date="2026-01-01", history=[["2025-12-01", 29]])
            file.write_text(json.dumps({"test": [original]}))
            self.assertEqual(audit(file.parent, write=True), 0)
            saved = file.read_bytes()
            self.assertEqual(audit(file.parent, write=True), 0)
            self.assertEqual(saved, file.read_bytes())
            data = json.loads(saved)
            self.assertEqual(data["test"][0], dict(original, rawSize="50 ML", size="50 ml"))
            row = dict(original, product_id="test", price="28", listPrice="")
            merge(data, [row], "2026-01-02")
            self.assertEqual(data["test"][0]["history"][-1], ["2026-01-01", 30])
            with self.assertRaises(ValueError):
                merge(data, [dict(row, size="50 oz")], "2026-01-03")

    def test_bad_input_leaves_files_alone(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()) as report:
            file = Path(tmp) / "offers.json"
            original = json.dumps({"x": [{"size": s, "store": "A"} for s in ("1oz", "1 oz", "box")]})
            file.write_text(original)
            self.assertEqual(audit(file.parent, write=True), 1)
            self.assertEqual(file.read_text(), original)
            self.assertIn("duplicate store", report.getvalue())
            self.assertIn("box", report.getvalue())
