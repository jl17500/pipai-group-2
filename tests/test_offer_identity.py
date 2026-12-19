"""Regression coverage for scent names sold in several different formats."""
import unittest
from backend.library_api import CATALOG
from tools.catalog import record_prices


class OfferIdentityTest(unittest.TestCase):
    def test_wood_sage_candle_does_not_quote_cologne(self):
        candle = next(p for p in CATALOG if p["id"] == "B00NX64AF4")
        self.assertEqual(candle["category"], "candle")
        for offer in candle.get("offers", []):
            self.assertNotIn("P417179", offer["url"])
            self.assertNotIn("cologne", offer["url"].lower())

    def test_candle_format_in_snapshot_import(self):
        with self.assertRaises(ValueError):
            record_prices.validate_identity("candle", {"size": "30 ml", "url": "https://store.example/sea-salt-cologne"})
        record_prices.validate_identity("candle", {"size": "7 oz", "url": "https://store.example/sea-salt-candle"})

    def test_catalog_formats(self):
        for p in CATALOG:
            for offer in p.get("offers", []):
                record_prices.validate_identity(p["category"], offer)
