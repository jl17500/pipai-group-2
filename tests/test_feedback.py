"""Check default comparisons, withdrawal and the separate invitation study boundary."""
import os
import unittest
from unittest.mock import patch

import psycopg

from app import app
from backend.library_api import MATCHER, PREFERENCES
from backend.pilot import experiment
from model.personalization import score_for
from tests.test_library import create_user
from tests.test_quiz_options import payload
from tools.reports.model_comparison import report, summarize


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

    def test_same_people_same_items(self):
        rows = [dict(member=1, stars=5, live=3, candidate=5, quiz_only=2),
                dict(member=2, stars=2, live=2, candidate=3, quiz_only=2)]
        stats = summarize(rows + [rows[1]], paired=True)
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
        candidate, version = experiment()
        expected = score_for(item, candidate.scores(quiz, before["ratings"]))
        saved = self.post("rate", id=self.pid, stars=1.5, candidate=5, prior_count=999, source="log")
        self.assertNotIn("candidate", str(saved))
        self.assertEqual(saved["ratings"][0]["firstPrediction"],
                         score_for(item, MATCHER.scores(quiz, before["ratings"])))
        snapshot = self.snapshots()
        self.assertEqual(snapshot[self.pid], dict(stars=1.5, prior_count=1, candidate=expected,
            quiz_only=score_for(item, MATCHER.scores(quiz, [])), candidate_version=version, source="log"))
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

    def test_predictor_outage_does_not_lose_rating(self):
        self.register()
        with patch("backend.library_api.compare_forecasts", side_effect=RuntimeError("unavailable")), \
                self.assertLogs(app.logger, level="ERROR"):
            saved = self.post("rate", id=self.pid, stars=4)
        self.assertEqual(saved["ratings"][0]["stars"], 4)
        self.assertFalse(self.snapshots())
