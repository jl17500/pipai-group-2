"""Run against a disposable database using TEST_DATABASE_URL."""
import csv
import os
import unittest
from contextlib import contextmanager
from uuid import uuid4
from unittest.mock import patch

import psycopg
from psycopg import sql

from app import app
from tools.reports.export_shelf import shelf_rows
from tools.catalog.record_prices import merge
from pathlib import Path
from backend.library_api import CATALOG, MATCHER, POLICY, valid_stars
from model.survey_model import ABOUT_YOU, GRIDS


@contextmanager
def fresh_preview_schema():
    # A previous run may have seeded its preview against an older catalog.
    schema = sql.Identifier("test_preview_" + uuid4().hex)
    with patch("backend.preview_profiles.PREVIEW_SCHEMA", schema):
        try:
            yield
        finally:
            with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
                db.execute(sql.SQL("drop schema if exists {} cascade").format(schema))


def create_user(client):
    name = uuid4().hex
    user = dict(username=name, email=name + "@example.invalid", password=uuid4().hex)
    result = client.post("/api/register", json=user)
    assert result.status_code == 200, result.data
    return user


class CatalogTest(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(len(CATALOG), len({p["id"] for p in CATALOG}))
        self.assertEqual({p["category"] for p in CATALOG}, {
            "perfume", "candle", "shampoo", "conditioner", "oil", "lotion", "wash",
            "mist", "laundry", "deodorant", "aftershave", "soap", "styling",
        })

    def test_care_catalog_sources(self):
        with (Path(__file__).resolve().parents[1] / "catalog" / "care_sources.csv").open(encoding="utf8") as f:
            rows = list(csv.DictReader(f))
        care = {p["id"]: p for p in CATALOG if "mix" not in p}
        self.assertEqual(len(rows), len(care))
        self.assertEqual({r["product_id"] for r in rows}, set(care))
        self.assertEqual(len({r["product_url"] for r in rows}), len(care))
        for r in rows:
            product = care[r["product_id"]]
            self.assertEqual(product["url"], r["product_url"])
            self.assertTrue(product["image"].startswith("https://"))
            self.assertTrue(r["source_terms"] and product["notes"])
            if r["candidate_parent_asin"]:
                self.assertEqual(r["amazon_status"], "unconfirmed")
                self.assertNotIn("average", product)
        self.assertEqual(care["care-tide-original"]["brand"], "Tide")
        self.assertEqual(care["care-tide-original"]["category"], "laundry")
        self.assertEqual(care["care-tide-original"]["reviewCount"], 3206)
        self.assertNotIn("average", care["care-gain-original"])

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
                if "icon" in o:
                    self.assertTrue((Path(__file__).resolve().parents[1]/"frontend"/"public"/"stores"/o["icon"]).is_file())
                else:
                    self.assertEqual(o["store"], p["brand"])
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
        from backend.preview_profiles import PROFILES, enable
        headers = {"X-Test-Profile": "maya"}
        personal = self.client.get("/api/profile").json
        self.assertNotIn("testProfiles", personal)
        self.assertEqual(self.client.get("/api/profile", headers=headers).status_code, 403)
        categories = {p["id"]: p["category"] for p in CATALOG}
        with patch.dict(app.config), fresh_preview_schema():
            enable(app)
            for name, (family, _, _) in PROFILES.items():
                profile = self.client.get("/api/profile", headers={"X-Test-Profile": name}).json
                self.assertTrue(profile["isTest"])
                self.assertEqual(profile["family"], family.lower())
                self.assertEqual(set(profile["friends"]), PROFILES.keys() - {name})
                self.assertEqual(len(profile["matches"]), 5)
                self.assertGreaterEqual(len(profile["saved"]), 10)
                self.assertGreaterEqual(len(profile["ratings"]), 25)
                # Each category gets a saved item. Only the remaining products can be rated.
                saved = set(profile["saved"])
                rated = {r["id"] for r in profile["ratings"]}
                self.assertTrue(saved.isdisjoint(rated))
                self.assertEqual({categories[pid] for pid in saved}, set(categories.values()))
                self.assertEqual({categories[pid] for pid in rated},
                                 {categories[pid] for pid in categories.keys() - saved})
                self.assertTrue(all(any(r["id"] == "B0C4CG4NCZ" for r in rows)
                                    for rows in profile["friends"].values()))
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

    def test_guest_results_require_email_even_after_refresh(self):
        from tools.evaluation.cold_start_audit import scenarios
        answers = next(scenarios())
        self.assertNotIn("preview", self.client.get("/api/profile").json)
        locked = self.post("matches", answers=answers)
        for state in [locked, self.client.get("/api/profile").json,
                      self.post("rate", id=CATALOG[0]["id"], stars=4)]:
            self.assertTrue(state["resultsLocked"])
            self.assertFalse({"estimates", "personal", "family", "matches", "firstChoices"} & state.keys())
            self.assertTrue(all(r["firstPrediction"] is None for r in state["ratings"]))
            # The sign-up teaser echoes the person's own answers, never products or scores.
            self.assertEqual(set(state["preview"]), {"families", "firstChoices"})
            self.assertEqual(state["preview"]["firstChoices"], ["coconut", "cabin_wood_fire", "vanilla_tonka"])
            self.assertEqual(state["preview"]["families"][0], "sweet")
        self.assertEqual(self.client.post("/api/matches", json={}).status_code, 403)
        self.assertEqual(self.client.get("/api/recommend", query_string=answers).status_code, 403)
        name = uuid4().hex
        fields = dict(username=name, password=uuid4().hex)
        for email in [None, "", "invalid", "broken@.com"]:
            self.assertEqual(self.client.post("/api/register", json=dict(fields,email=email)).status_code, 400)
        email = name + "@example.invalid"
        unlocked = self.post("register", email=email.upper(), **fields)
        self.assertNotIn("preview", unlocked)
        self.assertEqual(unlocked["firstChoices"], locked["preview"]["firstChoices"])
        self.assertEqual(unlocked["families"], locked["preview"]["families"])
        self.assertNotIn(email, str(unlocked))
        self.assertEqual(len(unlocked["matches"]), 5)
        self.assertEqual(self.client.get("/api/recommend", query_string=answers).status_code, 200)
        self.assertEqual(self.client.get("/api/recommend").status_code, 400)
        self.post("logout")
        self.client.get("/api/profile")
        other = dict(fields, email=email, username=uuid4().hex)
        self.assertEqual(self.client.post("/api/register", json=other).status_code, 409)
        self.assertEqual(self.post("login", username=email, password=fields["password"])["matches"],
                         unlocked["matches"])

    def test_rate_new_products_and_reload(self):
        from tests.test_quiz_options import payload
        create_user(self.client)
        self.post("matches", answers=payload())
        ratings = {}
        for name, category, stars in [("Fiji", "deodorant", 4), ("Fiji", "wash", 3),
                                      ("Pure Peace", "wash", 4.5), ("Pacific Chill", "perfume", 5)]:
            pid = next(p["id"] for p in CATALOG if p["name"] == name and p["category"] == category
                       and p.get("brand") in {"Old Spice", "method", "Louis Vuitton"})
            self.post("rate", id=pid, stars=stars)
            ratings[pid] = stars
        profile = self.client.get("/api/profile").json
        self.assertEqual({r["id"]: r["stars"] for r in profile["ratings"]}, ratings)

    def test_normal_result_is_saved_without_study(self):
        from tests.test_quiz_options import payload
        first = payload(avoid={"shampoo": ["vanilla"]})
        self.assertTrue(self.post("matches", answers=first)["resultsLocked"])
        name = uuid4().hex
        user = dict(username=name, password=uuid4().hex, email=name+"@example.invalid")
        ready = self.post("register", **user)
        self.assertNotIn("pilotTag", ready)
        pid = ready["matches"][0]["id"]
        self.post("rate", id=pid, stars=1)
        self.post("rate", id=pid, stars=4.5)
        self.post("matches", swap=ready["matches"][1]["id"])
        self.post("matches")
        again = self.post("matches", answers=payload())
        with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
            rows = db.execute("""select q.preferences,q.initial_result,r.stars from profiles p
                join survey_responses q on q.visitor_id=p.id
                left join product_ratings r on r.response_id=q.id and r.product_id=%s
                where p.username=%s order by q.id""", (pid, name)).fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0][0]["avoid"], first["preferences"]["avoid"])
            self.assertEqual(rows[0][2], 4.5)
            self.assertIsNone(rows[1][2])
            for (_, result, _), response in zip(rows, [ready, again]):
                self.assertEqual(result["families"], response["families"])
                self.assertEqual(result["matches"], [
                    dict(m, percent=int(m["predicted"]*20+.5)) for m in response["matches"]])
            self.assertIsNone(db.execute("""select 1 from pilot_members m join profiles p on p.id=m.profile_id
                                          where p.username=%s""", (name,)).fetchone())

    def test_personal_scores_survive_signin_and_stay_private(self):
        from tests.test_quiz_options import payload
        user = create_user(self.client)
        answers = payload()
        original = self.post("matches", answers=answers)
        source = "care-8947981680814"  # Native Citrus & Herbal Musk
        related = "care-v46393468420409"  # ATTITUDE Herbal Musk Shampoo Bar
        low = self.post("rate", id=source, stars=1)
        high = self.post("rate", id=source, stars=5)
        self.assertLess(low["personal"][related], original["estimates"][related])
        self.assertGreater(high["personal"][related], original["estimates"][related])
        self.assertEqual(len(high["ratings"]), 1)
        self.post("logout")
        self.client.get("/api/profile")
        create_user(self.client)
        other = self.post("matches", answers=answers)
        self.assertEqual(other["matches"], original["matches"])
        self.assertNotIn("personal", other)
        self.post("logout")
        restored = self.post("login", email=user["email"], password=user["password"])
        self.assertEqual(restored["personal"], high["personal"])
        self.assertEqual(restored["ratings"], high["ratings"])
        reset = self.post("rate", id=source, stars=None)
        self.assertNotIn("personal", reset)
        self.assertEqual(reset["matches"], original["matches"])

    def test_signup_first_and_old_account(self):
        from tools.evaluation.cold_start_audit import scenarios
        user = create_user(self.client)
        pending = self.client.get("/api/profile").json
        self.assertTrue(pending["needsQuiz"])
        self.assertEqual(self.client.post("/api/sharing", json={"public": True}).status_code, 403)
        self.assertNotIn("personal", self.post("rate", id=CATALOG[0]["id"], stars=5))
        self.post("logout")
        self.assertTrue(self.post("login", username=user["username"], password=user["password"])["needsQuiz"])
        ready = self.post("matches", answers=next(scenarios()))
        with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
            db.execute("update profiles set email=null where username=%s", (user["username"],))
        legacy = self.client.get("/api/profile").json
        self.assertTrue(legacy["needsEmail"])
        self.assertNotIn("matches", legacy)
        self.assertEqual(self.post("email", email=user["email"])["matches"], ready["matches"])
        self.assertEqual(self.client.post("/api/email",json={"email":user["email"]}).status_code,400)

    def test_sign_in_with_finished_guest_quiz(self):
        from tests.test_quiz_options import payload
        user = create_user(self.client)
        self.post("logout")
        self.client.get("/api/profile")
        self.post("matches", answers=payload(avoid={"all":["vanilla"]}))
        after = self.post("login", username=user["email"], password=user["password"], useQuiz=True)
        self.assertEqual(after["preferences"]["avoid"], {"all":["vanilla"]})
        self.assertEqual(len(after["matches"]), 5)
        with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
            saved, = db.execute("""select initial_result from survey_responses q
                join profiles p on p.current_response=q.id where p.username=%s""",
                (user["username"],)).fetchone()
            self.assertEqual([m["id"] for m in saved["matches"]], [m["id"] for m in after["matches"]])

    def test_guest_upgrade_and_sharing(self):
        pid = CATALOG[-1]["id"]
        self.post("bookmark", id=pid, saved=True)
        self.post("rate", id=pid, stars=2.5)
        from tools.evaluation.cold_start_audit import scenarios
        user = create_user(self.client)
        self.assertEqual(self.post("matches", answers=next(scenarios()))["saved"], [pid])
        peer = app.test_client()
        peer.get("/api/profile")
        create_user(peer)
        peer.post("/api/matches", json={"answers": next(scenarios())})
        follow = {"username": user["username"], "follow": True}
        self.assertEqual(peer.post("/api/follow", json=follow).status_code, 400)
        self.post("sharing", public=True)
        result = peer.post("/api/follow", json=follow).json
        self.assertEqual(result["friends"][user["username"]][0]["stars"], 2.5)
        self.assertNotIn("firstPrediction", result["friends"][user["username"]][0])
        self.assertEqual(result["saved"], [])
        self.post("sharing", public=False)
        self.assertEqual(peer.get("/api/profile").json["friends"], {})
        self.post("logout")
        self.assertEqual(self.client.get("/api/profile").json["ratings"], [])
        self.assertEqual(self.post("login", **user)["ratings"][0]["stars"], 2.5)

    def test_cross_category_export(self):
        from tests.test_quiz_options import payload
        create_user(self.client)
        suggested = {p["id"] for p in self.post("matches", answers=payload())["matches"]}
        by_category = {p["category"]: p["id"] for p in CATALOG if p["id"] not in suggested}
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
        self.assertEqual(len(rows), len(by_category) - 1)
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

    def test_rating_adjustment(self):
        from tools.evaluation.cold_start_audit import scenarios
        create_user(self.client)
        self.post("matches", answers=next(scenarios()))
        source, shampoo, mist = "care-4439539646534", "care-4406035939398", "care-7934503125062"
        self.assertNotIn("personal", self.post("bookmark", id=source, saved=True))
        high = self.post("rate", id=source, stars=5)["personal"]
        low = self.post("rate", id=source, stars=0.5)["personal"]
        self.assertNotIn(source, high)
        for pid in shampoo, mist:
            self.assertGreater(high[pid], low[pid])
        self.assertNotIn("personal", self.post("rate", id=source, stars=None))

    def test_prediction_reveal_uses_pre_rating_snapshot(self):
        create_user(self.client)
        pid = "care-4439539646534"
        first = self.post("rate", id=pid, stars=3)
        self.assertIsNone(first["ratings"][0]["firstPrediction"])
        self.post("rate", id=pid, stars=None)
        answers = {k: v[0] for k, v in ABOUT_YOU.items()}
        answers.update({g + "_" + opt: i for g, options in GRIDS.items()
                        for i, opt in enumerate(options, 1)})
        self.post("matches", answers=answers)
        before = self.post("rate", id="care-6709437694022", stars=4.5)
        self.assertIn(pid, before["personal"])
        expected = before["personal"][pid]
        result = self.post("rate", id=pid, stars=0.5, firstPrediction=0.5)
        self.assertEqual(result["ratings"][0]["firstPrediction"], expected)
        self.assertEqual(result["ratings"][0]["stars"], 0.5)
        changed = self.post("matches", answers={k: 5-v if type(v) is int else v for k, v in answers.items()})
        self.assertNotEqual(changed["personal"][pid], expected)
        edited = self.post("rate", id=pid, stars=5)
        self.assertEqual(edited["ratings"][0]["firstPrediction"], expected)
        self.assertEqual(edited["ratings"][0]["stars"], 5)

    def test_independent_rating_keeps_quiz_context(self):
        create_user(self.client)
        answers = {k: v[0] for k, v in ABOUT_YOU.items()}
        answers.update({g + "_" + opt: i for g, options in GRIDS.items()
                        for i, opt in enumerate(options, 1)})
        first = self.post("matches", answers=answers)
        pid = next(pid for pid in MATCHER.care if pid not in {p["id"] for p in first["matches"]})
        self.post("rate", id=pid, stars=4.5)
        self.post("matches", answers={k: 5-v if type(v) is int else v for k, v in answers.items()})
        self.post("rate", id=pid, stars=2)
        with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as db:
            import hashlib
            import hmac
            token = self.client.get_cookie("scent_session").value
            uid, = db.execute("select profile_id from profile_sessions where token_hash=%s",
                              (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
            key = os.urandom(32)
            person = hmac.new(key, uid.encode(), hashlib.sha256).hexdigest()
            row, = [r for r in shelf_rows(db, key) if r["user_id"] == person]
        self.assertEqual(row["source"], "other_or_unknown")
        self.assertEqual(row["scent_clean_linen"], 1)
        self.assertNotIn("gender", row)
        self.assertAlmostEqual(row["prior_prediction"], first["estimates"][pid], places=5)
        self.assertEqual(row["rating"], 2)
        self.assertEqual(row["first_rating"], 4.5)

    @patch.dict(app.config, FAVORITE_FOURTH=False)
    def test_fourth_pick_keeps_snapshots_and_swap_behavior(self):
        create_user(self.client)
        from tools.evaluation.cold_start_audit import scenarios
        from model.cold_start import load_links, promotion_links
        answers = list(scenarios())[133]
        links = load_links("catalog", CATALOG)
        with patch.multiple("backend.library_api", NOTE_LINKS=links, PROMOTION_LINKS=promotion_links(links, CATALOG)):
            baseline = self.post("matches", answers=answers)["matches"]
            with patch.dict(app.config, FAVORITE_FOURTH=True):
                picks = self.post("matches", answers=answers)["matches"]
                self.assertNotEqual(picks[3], baseline[3])
                # The same fourth-slot rule acts on two different star rankings.
                expected = ("care-fe48117663006894", 4.1, "lotion") if os.getenv(
                    "SCENTBOOK_QUIZ_CANDIDATE") == "1" else ("B00LIOGDXU", 4.41, "candle")
                self.assertEqual(picks[3]["id"], expected[0])
                self.assertEqual(picks[3]["predicted"], expected[1])
                self.assertEqual(picks[:3] + picks[4:], baseline[:3] + baseline[4:])
                more = self.post("matches")["matches"]
                self.assertEqual(more[:5], picks)
                swapped = self.post("matches", swap=picks[3]["id"])["matches"]
                self.assertEqual(swapped[:3] + swapped[4:], more[:3] + more[4:])
                self.assertEqual(MATCHER.items[swapped[3]["id"]]["category"], expected[2])
            self.assertEqual(self.client.get("/api/profile").json["matches"], swapped)
            self.assertEqual(self.post("matches", answers=answers)["matches"], baseline)

    def test_edit_after_swap_and_retake(self):
        create_user(self.client)
        answers = {k: v[0] for k, v in ABOUT_YOU.items()}
        answers.update({g + "_" + opt: i for g, options in GRIDS.items()
                        for i, opt in enumerate(options, 1)})
        state = self.post("matches", answers=answers)
        picks = state["matches"]
        detailed = os.getenv("SCENTBOOK_QUIZ_CANDIDATE") == "1"
        self.assertEqual(state['firstChoices'], ['clean_linen', 'air_after_rain', 'bergamot_lemon'])
        self.assertEqual(set(state["estimates"]), {p["id"] if detailed else p.get("mix", p["id"]) for p in CATALOG})
        self.assertEqual(len({MATCHER.items[m["id"]]["category"] for m in picks[:4]}), 4)
        for pick in picks:
            mix = pick["id"] if detailed else MATCHER.items[pick["id"]].get("mix", pick["id"])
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
        self.assertNotIn(picks[1]["id"], [m["id"] for m in self.post("matches", swap=picks[1]["id"])["matches"]])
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
            snapshot = """select prior_prediction,prediction_version,first_rated_at,stars
                          from shelf join profile_sessions using(profile_id)
                          where token_hash=%s and product_id=%s"""
            before = db.execute(snapshot, (*args, pid)).fetchone()
            self.assertAlmostEqual(before[0], picks[0]["predicted"], places=5)
            self.assertEqual(before[1], POLICY)
            self.assertIsNotNone(before[2])
            self.assertEqual(before[3], 3.5)
            self.post("rate", id=pid, stars=None)
            self.assertEqual(db.execute(query, args).fetchall(), [])
            self.assertEqual(db.execute(snapshot, (*args, pid)).fetchone(), (None,) * 4)
