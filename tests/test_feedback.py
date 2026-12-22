"""Check default comparisons, withdrawal and the separate invitation study boundary."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import psycopg

from app import app
from backend.library_api import CATALOG, MATCHER, MIXES, PREFERENCES
from backend.pilot import experiment
from model.personalization import score_for
from model.calibration import VERSION as CALIBRATION_VERSION
from model.ensemble import INPUTS, VERSION as ENSEMBLE_VERSION, ensemble
from model.profile_matcher import PROFILE_POLICY, ProfileMatcher, profile_prediction
from tools.evaluation.product_balance import product_weights, shared_categories
from tools.evaluation.scent_calibration import report as scent_report
from tools.evaluation.quiz_replay import QUERY as REPLAY
from tools.reports.export_shelf import FIELDS, shelf_rows
from tests.test_library import create_user
from tests.test_quiz_options import payload
from tools.reports.model_comparison import LEGACY_MODELS, comparison_table, product_delta, report, summarize


class ComparisonTest(unittest.TestCase):
    def test_single_product_matches_full_candidate(self):
        predictor, _ = experiment()
        quiz = PREFERENCES.parse(payload())
        ids = list(predictor.items)[::81]
        history = [dict(id=pid, stars=1 + i % 5) for i, pid in enumerate(ids)]
        for earlier in ([], history[:3], history):
            all_scores = predictor.scores(quiz, earlier)
            for pid in ("care-4439539646534", "B0C4CG4NCZ", ids[0]):
                one = predictor.scores(quiz, earlier, target=pid)
                self.assertEqual(set(one[0]), {pid})
                item = predictor.items[pid]
                self.assertEqual(score_for(item, one), score_for(item, all_scores))

    def test_no_amazon_matches_full_profile_model(self):
        model = ProfileMatcher(CATALOG, MIXES)
        answers = PREFERENCES.parse(payload())
        history = [dict(id=p, stars=1 + i % 5) for i, p in enumerate(list(model.items)[::81])]
        base = MATCHER.scores(answers, [])[0]
        for earlier in ([], history[:3], history):
            full = model.scores(answers, earlier)
            for pid in ("care-4439539646534", "B0C4CG4NCZ", history[0]["id"]):
                item = model.items[pid]
                expected = score_for(item, full)
                with patch.dict(item, average=1, reviewCount=999999):
                    self.assertEqual(profile_prediction(item, model.items, base, earlier), expected)

    def test_rare_categories_do_not_leak_across_training_splits(self):
        fit = {"aftershave": ["a"], "wash": ["b"]}
        test = {"styling": ["c"], "wash": ["d"]}
        self.assertEqual(shared_categories(fit, test), ({"wash": ["b"]}, {"wash": ["d"]}))
        with self.assertRaises(ValueError):
            shared_categories({"wash": ["a"]}, {"aftershave": ["b"]})

    def test_ensemble_handles_missing_predictions(self):
        predictions = dict(zip(INPUTS, [5, 4, 2, 3, 1]))
        self.assertEqual(ensemble(predictions), (3, 5))
        predictions["popularity"] = None
        self.assertEqual(ensemble(predictions), (3.5, 4))
        self.assertEqual(ensemble({"live": 3.25}), (3.25, 1))
        self.assertEqual(ensemble({}), (None, 0))
        weights = dict.fromkeys(INPUTS, 1)
        weights["live"] = 2
        self.assertEqual(ensemble(predictions, weights=weights), (3.8, 4))
        weights["live"] = -1
        with self.assertRaises(ValueError):
            ensemble(predictions, weights=weights)

    def test_six_way_pairing_and_product_balance(self):
        a = dict(member=1, product="a", stars=5, live=5, candidate=4, quiz_only=2,
                 no_amazon=3, popularity=4, ensemble=4, category="wash", source="log", suggested=False, prior_count=4)
        b = dict(a, product="b", member=2, live=4, popularity=5)
        rows = [a, dict(a, member=3), b]
        missing = [dict(b, member=4, popularity=None), dict(a, member=5, no_amazon=None)]
        stats = summarize(rows + missing, models=LEGACY_MODELS, paired=True)
        self.assertEqual((stats["people"], stats["ratings"]), (3, 3))
        self.assertEqual(stats["errors"], (1/3, 3, 1, 2, 2/3, 1))
        table = " ".join(comparison_table(rows + missing))
        self.assertIn("Category · wash | 5 | 3 | 3", table)
        self.assertIn("3–4 earlier | 5 | 3 | 3", table)
        self.assertIn("No public score · wash | 1 | 1 | 1", table)
        self.assertAlmostEqual(stats["popularity_delta"]["mean"], 1/3, places=4)
        self.assertEqual(product_weights(["a", "a", "b"]), [.75, .75, 1.5])
        self.assertEqual(product_delta(rows), 0)
        self.assertIsNone(summarize(missing, models=LEGACY_MODELS))
        self.assertIn("Too few accounts", " ".join(comparison_table(rows)))
        for row, winner in ((a, "Live had lower"), (b, "Popularity had lower")):
            table = comparison_table([dict(row, member=i) for i in range(6)])
            self.assertIn(winner, " ".join(table))

    def test_same_people_same_items(self):
        rows = [dict(member=1, stars=5, live=3, candidate=5, quiz_only=2),
                dict(member=2, stars=2, live=2, candidate=3, quiz_only=2)]
        stats = summarize(rows + [rows[1]], paired=True, models=("live", "candidate", "quiz_only"))
        self.assertEqual(stats["errors"], (1, .5, 1.5))
        self.assertEqual(stats["candidate_delta"]["mean"], -.5)
        self.assertEqual(stats["quiz_delta"]["mean"], .5)
        self.assertIsNone(stats["candidate_delta"]["ci95"])
        self.assertIsNone(summarize([]))


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "Set TEST_DATABASE_URL")
class FeedbackTest(unittest.TestCase):
    def setUp(self):
        self.url = os.environ["TEST_DATABASE_URL"]
        setting = patch.dict(os.environ, DATABASE_URL=self.url)
        setting.start()
        self.addCleanup(setting.stop)
        self.client = app.test_client()
        self.client.get("/api/profile")
        self.pid = "care-4439539646534"

    def post(self, path, **data):
        response = self.client.post("/api/" + path, json=data)
        self.assertEqual(response.status_code, 200, response.data)
        return response.json

    def register(self):
        self.user = create_user(self.client)
        return self.post("matches", answers=payload())

    def snapshots(self):
        with psycopg.connect(self.url) as db:
            return dict(db.execute("""select product_id, comparison from shelf s join profiles p on p.id=s.profile_id
                                      where username=%s and comparison is not null""", (self.user["username"],)))

    def evaluation(self):
        key = os.urandom(32)
        with psycopg.connect(self.url) as db:
            uid, = db.execute("select id from profiles where username=%s", (self.user["username"],)).fetchone()
            person = hmac.new(key, uid.encode(), hashlib.sha256).hexdigest()
            rows = [r for r in shelf_rows(db, key) if r["user_id"] == person]
            replayed = {r[1] for r in db.execute(REPLAY) if r[0] == uid}
            self.assertEqual({r["product_id"] for r in rows}, replayed)
            return rows

    def test_regular_ratings_skip_retired_forecasts(self):
        self.register()
        with patch("backend.library_api.pilot.experiment") as candidate:
            self.post("rate", id="B0C4CG4NCZ", stars=4, candidate=5, ensemble=5, scent_only=5)
            candidate.assert_not_called()
        snapshot = self.snapshots()["B0C4CG4NCZ"]
        self.assertFalse({"candidate", "candidate_version", "ensemble", "ensemble_count",
                          "ensemble_version", "scent_only"} & snapshot.keys())
        row, = self.evaluation()
        for key in ("candidate", "candidate_version", "ensemble", "ensemble_count", "ensemble_version"):
            self.assertIsNone(row[key])
        record = dict(snapshot, member=1, product=row["product_id"], live=row["prior_prediction"], suggested=False)
        text = "\n".join(comparison_table([record]))
        self.assertIn("| Live | Quiz only | No Amazon | Popularity | Capped personal |", text)
        self.assertIn("| All | 1 | 1 | 1 |", text)
        self.assertNotIn("Experimental |", text)
        self.assertNotIn("Ensemble |", text)

    def test_calibration_follows_prior_first_ratings_only(self):
        self.register()
        first = self.post("rate", id=self.pid, stars=.5, calibrated=5, calibrated_count=900)
        live = first["ratings"][0]["firstPrediction"]
        self.assertGreater(live, 1.5)
        frozen = self.snapshots()[self.pid]
        self.assertEqual((frozen["calibrated"], frozen["calibrated_count"]), (live, 0))
        self.assertNotIn("calibrated", str(first))
        self.post("rate", id=self.pid, stars=5)
        self.assertEqual(self.snapshots()[self.pid], frozen)
        second = self.post("rate", id="B0C4CG4NCZ", stars=5, calibrated=.5)
        score = second["ratings"][0]["firstPrediction"]
        row = self.snapshots()["B0C4CG4NCZ"]
        self.assertEqual(row["calibrated_count"], 1)
        self.assertEqual(row["calibrated"], round(score - .25, 2))
        self.assertNotIn("ensemble", row)
        exported = next(r for r in self.evaluation() if r["product_id"] == "B0C4CG4NCZ")
        for key in ("calibrated", "calibrated_count", "calibrated_version"):
            self.assertEqual(row[key], exported[key])
        with psycopg.connect(self.url) as db:
            text = scent_report(db)
            self.assertIn("Capped quiz", text)
            self.assertNotIn(self.user["username"], text)
            self.assertEqual(db.execute("show transaction_read_only").fetchone(), ("on",))
        self.post("rate", id=self.pid, stars=None)
        self.post("rate", id="care-tide-original", stars=2)
        self.assertEqual(self.snapshots()["care-tide-original"]["calibrated_count"], 1)

    def test_export_obeys_opt_out_and_freezes_context(self):
        self.register()
        pid = "B0C4CG4NCZ"
        initial = self.post("rate", id=pid, stars=4, source="log", seen=True, reviewsSeen=False,
                            no_amazon=0, popularity=1, review_count=3)
        snapshot = self.snapshots()[pid]
        self.assertEqual(snapshot["no_amazon"], snapshot["quiz_only"])
        self.assertEqual(snapshot["calibrated"], snapshot["quiz_only"])
        self.assertNotIn("candidate", snapshot)
        self.assertNotIn("ensemble", snapshot)
        self.assertNotIn("ensemble", str(initial))
        self.assertEqual((snapshot["popularity"], snapshot["review_count"]), (4.2, 78))
        self.assertEqual((snapshot["match_seen"], snapshot["reviews_seen"]), (True, False))
        self.assertNotIn("no_amazon", str(initial))
        self.post("rate", id=pid, stars=1, seen=False, reviewsSeen=True)
        self.assertEqual(snapshot, self.snapshots()[pid])
        row, = self.evaluation()
        self.assertEqual(set(row), set(FIELDS))
        self.assertEqual((row["first_rating"], row["rating"], row["popularity"]), (4, 1, 4.2))
        self.assertNotIn(self.user["username"], str(row))
        self.assertFalse({"email", "gender", "marked_purchased", "match_verdict"} & row.keys())
        before = self.client.get("/api/profile").json
        off = self.post("feedback-settings", compare=False)
        for key in ("matches", "estimates", "personal", "ratings", "preferences"):
            self.assertEqual(before.get(key), off.get(key))
        self.assertFalse(self.evaluation())
        self.post("rate", id="care-tide-original", stars=4)
        self.post("feedback-settings", compare=True)
        self.post("rate", id=self.pid, stars=2, seen="false", reviewsSeen=1)
        row, = self.evaluation()
        self.assertEqual(row["product_id"], self.pid)
        self.assertEqual(row["calibrated_count"], 0)
        self.assertIsNone(row["ensemble_count"])
        for field in ("popularity", "review_count", "match_seen", "reviews_seen"):
            self.assertIsNone(row[field])
        self.post("rate", id=self.pid, stars=None)
        self.assertFalse(self.evaluation())

    def test_read_guard_and_legacy_snapshots(self):
        self.register()
        self.post("rate", id=self.pid, stars=3)
        sql = (Path(__file__).resolve().parents[1] / "db/reports/quiz_results.sql").read_text()
        with psycopg.connect(self.url) as db:
            uid, = db.execute("select id from profiles where username=%s", (self.user["username"],)).fetchone()
            db.execute("""update shelf set comparison=comparison-'no_amazon'-'no_amazon_version'
                          -'popularity'-'popularity_version'-'match_seen'-'reviews_seen'
                          -'ensemble'-'ensemble_version'-'ensemble_count'-'category'
                          -'calibrated'-'calibrated_count'-'calibrated_version'
                          where profile_id=%s""", (uid,))
        row, = self.evaluation()
        self.assertIsNone(row["no_amazon"])
        self.assertIsNone(row["calibrated"])
        with psycopg.connect(self.url) as db:
            self.assertIn("unavailable", report(db))
        with psycopg.connect(self.url) as db:
            def count():
                return next(r[1] for r in db.execute(sql) if r[0] == "Total")
            before = count()
            # Simulate a stale snapshot to test the read guard independently of deletion.
            db.execute("update profiles set comparison_since='infinity' where id=%s", (uid,))
            self.assertEqual(count(), before - 1)
        self.assertFalse(self.evaluation())
        self.post("feedback-settings", compare=True)
        self.assertFalse(self.evaluation())
        self.post("feedback-settings", compare=False)

    def test_account_controls(self):
        path = "/api/feedback-settings"
        self.assertEqual(self.client.post(path, json={"compare": True}).status_code, 403)
        self.user = create_user(self.client)
        self.assertEqual(self.client.post(path, json={"compare": True}).status_code, 403)
        initial = self.post("matches", answers=payload())
        self.assertTrue(initial["comparePredictions"])
        self.assertFalse(initial["sharing"])
        self.assertNotIn("pilotTag", initial)
        self.assertFalse(initial["ratingPromptHidden"])
        for body in ({"compare": 1}, {"compare": "yes"}, {"hidePrompt": 0}, {"compare": True, "user": "x"}):
            self.assertEqual(self.client.post(path, json=body).status_code, 400)
        self.post("feedback-settings", hidePrompt=True)
        saved = self.client.get("/api/profile").json
        self.assertTrue(saved["ratingPromptHidden"])
        self.assertTrue(saved["comparePredictions"])

    def test_default_and_opt_out_across_sessions(self):
        initial = self.register()
        self.assertTrue(initial["comparePredictions"])
        self.post("rate", id=self.pid, stars=4.5, source="log")
        self.assertEqual(self.snapshots()[self.pid]["stars"], 4.5)
        self.post("feedback-settings", compare=True)
        self.assertIn(self.pid, self.snapshots())

        other = app.test_client()
        self.assertTrue(other.post("/api/login", json=self.user).json["comparePredictions"])
        off = self.post("feedback-settings", compare=False)
        self.assertFalse(off["comparePredictions"])
        self.assertFalse(self.snapshots())
        self.assertEqual(off["ratings"][0]["stars"], 4.5)
        self.assertIsNotNone(off["ratings"][0]["firstPrediction"])

        # A page opened before the opt-out can still send the old rating context.
        stale = other.post("/api/rate", json=dict(id="care-tide-original", stars=1, source="log"))
        self.assertFalse(stale.json["comparePredictions"])
        self.assertFalse(self.snapshots())
        self.post("logout")
        self.assertFalse(self.post("login", **self.user)["comparePredictions"])
        self.assertFalse(self.post("matches", answers=payload())["comparePredictions"])
        self.post("feedback-settings", compare=True)
        self.post("rate", id="care-gain-original", stars=3)
        self.assertEqual(set(self.snapshots()), {"care-gain-original"})

    def test_guest_ratings_stay_out_after_signup(self):
        self.post("matches", answers=payload())
        self.post("rate", id=self.pid, stars=2)
        self.user = create_user(self.client)
        self.assertTrue(self.client.get("/api/profile").json["comparePredictions"])
        self.post("rate", id=self.pid, stars=3)
        self.assertFalse(self.snapshots())
        self.assertFalse(self.evaluation())
        self.post("rate", id="B0C4CG4NCZ", stars=4)
        self.assertEqual(self.snapshots()["B0C4CG4NCZ"]["calibrated_count"], 0)

    def test_no_backfill_edits_or_duplicate_ratings(self):
        self.register()
        self.post("feedback-settings", compare=False)
        with patch("backend.library_api.compare_forecasts") as predict:
            self.post("rate", id="care-tide-original", stars=5, compare=True)
            predict.assert_not_called()
        before = self.post("feedback-settings", compare=True)
        self.assertTrue(before["comparePredictions"])
        self.assertNotIn("pilotTag", before)
        self.assertFalse(self.snapshots())
        self.post("bookmark", id=self.pid, saved=True)
        quiz = PREFERENCES.parse(payload())
        item = MATCHER.items[self.pid]
        saved = self.post("rate", id=self.pid, stars=1.5, candidate=5, prior_count=999, source="log")
        self.assertNotIn("candidate", str(saved))
        self.assertEqual(saved["ratings"][0]["firstPrediction"],
                         score_for(item, MATCHER.scores(quiz, before["ratings"])))
        snapshot = self.snapshots()
        neutral = profile_prediction(item, MATCHER.items, MATCHER.scores(quiz, [])[0], before["ratings"])
        self.assertEqual(snapshot[self.pid], dict(stars=1.5, prior_count=1,
            calibrated=saved["ratings"][0]["firstPrediction"], calibrated_count=0,
            calibrated_version=CALIBRATION_VERSION, category=item["category"],
            quiz_only=score_for(item, MATCHER.scores(quiz, [])), source="log",
            no_amazon=neutral,
            no_amazon_version=PROFILE_POLICY, popularity_version="public-average-1",
            popularity=None, review_count=None, match_seen=None, reviews_seen=None))
        self.post("matches", answers=payload(strength="subtle"))
        self.post("rate", id=self.pid, stars=4)
        self.post("rate", id="care-tide-original", stars=3)
        self.assertEqual(self.snapshots(), snapshot)
        self.post("rate", id=self.pid, stars=None)
        self.post("rate", id=self.pid, stars=5)
        self.assertFalse(self.snapshots())
        self.post("rate", id="B0C4CG4NCZ", stars=3, source="detail")
        self.post("rate", id="care-gain-original", stars=2, source="invalid")
        self.assertEqual(self.snapshots()["care-gain-original"]["source"], "unknown")
        with psycopg.connect(self.url) as db:
            text = report(db)
        self.assertIn("3+ (primary)", text)
        self.assertNotIn(self.user["username"], text)
        self.assertNotIn("care-gain-original", text)
        after = self.post("feedback-settings", compare=False)
        self.assertEqual(len(after["ratings"]), 4)
        self.assertFalse(self.snapshots())
        self.post("feedback-settings", compare=True)
        self.post("rate", id="B0C4CG4NCZ", stars=1)
        self.assertFalse(self.snapshots())

    def test_existing_six_way_history_and_new_records_stay_separate(self):
        self.register()
        self.post("rate", id=self.pid, stars=1)
        legacy = dict(candidate=3.5, candidate_version="synthetic-v1", ensemble=3.75,
                      ensemble_count=4, ensemble_version=ENSEMBLE_VERSION)
        with psycopg.connect(self.url) as db:
            db.execute("""update shelf set comparison=(comparison-'calibrated'-'calibrated_count'
                          -'calibrated_version') || %s::jsonb
                          where profile_id=(select id from profiles where username=%s)""",
                       (json.dumps(legacy), self.user["username"]))
        history = self.client.get("/api/profile").json["ratings"]
        item = MATCHER.items["B0C4CG4NCZ"]
        expected = score_for(item, MATCHER.scores(PREFERENCES.parse(payload()), history))
        current = self.post("rate", id=item["id"], stars=4)
        self.assertEqual(current["ratings"][0]["firstPrediction"], expected)
        snapshots = self.snapshots()
        self.assertNotIn("calibrated", snapshots[self.pid])
        self.assertEqual(snapshots[item["id"]]["calibrated_count"], 1)
        self.assertEqual(snapshots[item["id"]]["calibrated"], round(expected - .25, 2))
        with psycopg.connect(self.url) as db:
            text = report(db)
        earlier = next(r for r in self.evaluation() if r["product_id"] == self.pid)
        self.assertEqual({k: earlier[k] for k in legacy}, legacy)
        self.assertIn("## Historical", text)
        self.assertIn("## Current", text)
        self.assertIn("Capped personal `unavailable`", text)
        self.assertIn(f"Capped personal `{CALIBRATION_VERSION}`", text)
        self.assertIn("Likes after a dislike |", text)

    def test_calibration_outage_keeps_other_predictions(self):
        self.register()
        with patch("backend.library_api.calibrated_prediction", side_effect=RuntimeError("unavailable")), \
                self.assertLogs(app.logger, level="ERROR"):
            saved = self.post("rate", id="B0C4CG4NCZ", stars=2)
        row = self.snapshots()["B0C4CG4NCZ"]
        self.assertEqual(row["popularity"], 4.2)
        self.assertIsNotNone(row["no_amazon"])
        self.assertIsNotNone(row["quiz_only"])
        self.assertIsNotNone(saved["ratings"][0]["firstPrediction"])
        self.assertIsNone(row["calibrated"])
        self.assertIsNone(row["calibrated_count"])
        self.assertEqual(saved["ratings"][0]["stars"], 2)

    def test_predictor_outage_does_not_lose_rating(self):
        self.register()
        with patch("backend.library_api.compare_forecasts", side_effect=RuntimeError("unavailable")), \
                self.assertLogs(app.logger, level="ERROR"):
            saved = self.post("rate", id=self.pid, stars=4)
        self.assertEqual(saved["ratings"][0]["stars"], 4)
        self.assertFalse(self.snapshots())
