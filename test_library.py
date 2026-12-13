"""Run against a disposable database using TEST_DATABASE_URL."""
import os
import unittest
from uuid import uuid4
from unittest.mock import patch

import psycopg

from app import app
from export_shelf import shelf_rows
from record_prices import merge
from pathlib import Path
from library_api import CATALOG, valid_stars
from model.survey_model import ABOUT_YOU, GRIDS


class CatalogTest(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(len(CATALOG), len({p["id"] for p in CATALOG}))
        self.assertEqual(len({p["category"] for p in CATALOG}), 10)

    def test_displayed_rating(self):
        item = next(p for p in CATALOG if p["id"] == "B0C4CG4NCZ")
        self.assertEqual((item["average"], item["reviewCount"]), (4.2, 78))
        for p in CATALOG:
            if "average" in p:
                self.assertTrue(0 < p["average"] <= 5 and p["reviewCount"] > 0)

    def test_offers(self):
        for p in CATALOG:
            seen = set()
            for o in p.get("offers", []):
                self.assertTrue(o["url"].startswith("https://"))
                self.assertGreater(o["price"], 0)
                self.assertTrue((Path(__file__).parent/"frontend"/"public"/"stores"/o["icon"]).is_file())
                self.assertNotIn((o["store"], o["size"]), seen)
                seen.add((o["store"], o["size"]))
                if "listPrice" in o:
                    self.assertGreater(o["listPrice"], o["price"])

    def test_price_series(self):
        offer = dict(url="https://example.com/1", size="50 ml", store="Example", price=30, date="2026-01-01")
        data = {"test": [offer]}
        updated = dict(offer, product_id="test", price="28.95", listPrice="30")
        with self.assertRaises(ValueError):
            merge(data, [dict(updated, size="30 ml")], "2026-01-03")
        merge(data, [updated], "2026-01-03")
        self.assertEqual(offer["history"], [["2026-01-01", 30]])
        self.assertEqual(offer["price"], 28.95)
        with self.assertRaises(ValueError):
            merge(data, [updated], "2026-01-03")

    def test_scale(self):
        for value in [0.5, 1, 3.5, 5]:
            self.assertTrue(valid_stars(value))
        for value in [None, 0, False, True, "3", 1.25, 5.5]:
            self.assertFalse(valid_stars(value))


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "Set TEST_DATABASE_URL")
class LibraryTest(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, DATABASE_URL=os.environ["TEST_DATABASE_URL"])
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = app.test_client()
        self.client.get("/api/profile")

    def post(self, route, **data):
        result = self.client.post("/api/" + route, json=data)
        self.assertEqual(result.status_code, 200, result.data)
        return result.json

    def test_preview_profiles_isolated(self):
        from preview_profiles import PROFILES, enable
        headers = {"X-Test-Profile": "maya"}
        personal = self.client.get("/api/profile").json
        self.assertNotIn("testProfiles", personal)
        self.assertEqual(self.client.get("/api/profile", headers=headers).status_code, 403)
        with patch.dict(app.config):
            enable(app)
            for name, (family, _, _) in PROFILES.items():
                profile = self.client.get("/api/profile", headers={"X-Test-Profile": name}).json
                self.assertTrue(profile["isTest"])
                self.assertEqual(profile["family"], family.lower())
                self.assertEqual(set(profile["friends"]), PROFILES.keys() - {name})
                self.assertEqual(len(profile["matches"]), 5)
                self.assertEqual(len(profile["saved"]), 5)
                self.assertEqual(len(profile["ratings"]), 11)
            self.assertEqual(self.client.get("/api/profile", headers={"X-Test-Profile":"someone"}).status_code, 400)
            self.assertEqual(self.client.post("/api/login", headers=headers, json={}).status_code, 400)
            pid = "B0C4CG4NCZ"
            initial = self.client.get("/api/profile", headers=headers).json
            original = next(r["stars"] for r in initial["ratings"] if r["id"] == pid)
            try:
                self.client.post("/api/rate", headers=headers, json=dict(id=pid, stars=1.5))
                enable(app)
                self.assertEqual(self.client.get("/api/profile", headers=headers).json["ratings"][0]["stars"], 1.5)
                self.assertEqual(self.client.get("/api/profile").json["ratings"], personal["ratings"])
                with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
                    self.assertEqual(db.execute("select count(*) from profiles where id='maya'").fetchone()[0], 0)
            finally:
                self.client.post("/api/rate", headers=headers, json=dict(id=pid, stars=original))
        self.assertEqual(self.client.get("/api/profile").json, personal)

    def test_guest_upgrade_and_sharing(self):
        pid = CATALOG[-1]["id"]
        self.post("bookmark", id=pid, saved=True)
        self.post("rate", id=pid, stars=2.5)
        user = {"username": uuid4().hex, "password": uuid4().hex}
        self.assertEqual(self.post("register", **user)["saved"], [pid])
        peer = app.test_client()
        peer.get("/api/profile")
        peer.post("/api/register", json={"username": uuid4().hex, "password": uuid4().hex})
        follow = {"username": user["username"], "follow": True}
        self.assertEqual(peer.post("/api/follow", json=follow).status_code, 400)
        self.post("sharing", public=True)
        result = peer.post("/api/follow", json=follow).json
        self.assertEqual(result["friends"][user["username"]][0]["stars"], 2.5)
        self.assertEqual(result["saved"], [])
        self.post("sharing", public=False)
        self.assertEqual(peer.get("/api/profile").json["friends"], {})
        self.post("logout")
        self.assertEqual(self.client.get("/api/profile").json["ratings"], [])
        self.assertEqual(self.post("login", **user)["ratings"][0]["stars"], 2.5)

    def test_cross_category_export(self):
        by_category = {p["category"]: p["id"] for p in CATALOG}
        for pid in by_category.values():
            self.post("rate", id=pid, stars=3)
        self.post("rate", id=by_category["shampoo"], stars=4.5)
        self.post("rate", id=by_category["oil"], stars=None)
        self.post("bookmark", id=by_category["oil"], saved=True)
        with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
            import hashlib
            import hmac
            token = self.client.get_cookie("scent_session").value
            uid, = db.execute("select profile_id from profile_sessions where token_hash=%s",
                              (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
            key = os.urandom(32)
            person = hmac.new(key, uid.encode(), hashlib.sha256).hexdigest()
            rows = [r for r in shelf_rows(db, key) if r["user_id"] == person]
        self.assertEqual(len(rows), 9)
        self.assertEqual({r["category"] for r in rows}, set(by_category) - {"oil"})
        self.assertEqual([r["rating"] for r in rows if r["category"] == "shampoo"], [4.5])
        self.assertTrue(all(r["source"] == "other_or_unknown" for r in rows))

    def test_private_purchase(self):
        pid = CATALOG[-1]["id"]
        self.assertEqual(self.client.post("/api/purchase", json={"id": pid, "verdict": "yes"}).status_code, 400)
        self.assertEqual(self.post("purchase", id=pid, bought=True)["purchases"], {pid: None})
        self.assertEqual(self.post("purchase", id=pid, verdict="miss")["purchases"], {pid: "miss"})
        self.assertEqual(self.post("purchase", id=pid, verdict="close")["ratings"], [])
        self.assertEqual(self.client.get("/api/profile").json["purchases"], {pid: "close"})
        self.assertEqual(app.test_client().get("/api/profile").json["purchases"], {})
        self.assertEqual(self.post("purchase", id=pid, bought=False)["purchases"], {})

    def test_product_reports(self):
        pid = CATALOG[0]["id"]
        old = self.post("rate", id=pid, stars=4.5)
        for data in ({"id": "fake", "reason": "photo"}, {"id": pid, "reason": "other"},
                     {"id": pid, "reason": "photo", "note": "x" * 241}):
            self.assertEqual(self.client.post("/api/report", json=data).status_code, 400)
        self.assertEqual(old, self.post("report", id=pid, reason="photo"))
        note = uuid4().hex
        self.assertEqual(old, self.post("report", id=pid, reason="photo", note=note))
        with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
            rows = db.execute("""select product_id, reason, note from catalog_reports
                                where profile_id=(select profile_id from catalog_reports where note=%s)""",
                              (note,)).fetchall()
        self.assertEqual(rows, [(pid, "photo", note)])

    def test_edit_after_swap_and_retake(self):
        answers = {k: v[0] for k, v in ABOUT_YOU.items()}
        answers.update({g + "_" + opt: i for g, options in GRIDS.items()
                        for i, opt in enumerate(options, 1)})
        state = self.post("matches", answers=answers)
        picks = state["matches"]
        self.assertEqual(set(state["estimates"]), {p["mix"] for p in CATALOG if "mix" in p})
        self.assertFalse(any("mix" in p for p in CATALOG if p["category"] not in ("perfume", "candle")))
        for pick in picks:
            mix = next(p["mix"] for p in CATALOG if p["id"] == pick["id"])
            self.assertAlmostEqual(state["estimates"][mix], pick["predicted"], places=5)
        pid = picks[0]["id"]
        self.assertEqual(len(picks), 5)
        expanded = self.post("matches")["matches"]
        self.assertEqual(expanded[:5], picks)
        self.assertEqual(len({row["id"] for row in expanded}), 10)
        self.assertEqual(self.client.get("/api/profile").get_json()["matches"], expanded)
        swapped = self.post("matches", swap=expanded[7]["id"])["matches"]
        self.assertEqual(swapped[:7] + swapped[8:], expanded[:7] + expanded[8:])
        self.assertNotEqual(swapped[7]["id"], expanded[7]["id"])
        self.post("rate", id=pid, stars=4)
        self.assertNotIn(picks[1], self.post("matches", swap=picks[1]["id"])["matches"])
        self.assertNotIn(pid, [p["id"] for p in self.post("matches", answers=answers)["matches"]])
        self.post("rate", id=pid, stars=3.5)
        with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
            import hashlib
            token = self.client.get_cookie("scent_session").value
            query = """select product_id, stars from product_ratings pr
                       join survey_responses r on pr.response_id=r.id
                       join profile_sessions s on r.visitor_id=s.profile_id where s.token_hash=%s"""
            args = (hashlib.sha256(token.encode()).hexdigest(),)
            self.assertEqual(db.execute(query, args).fetchall(), [(pid, 3.5)])
            self.post("rate", id=pid, stars=None)
            self.assertEqual(db.execute(query, args).fetchall(), [])
