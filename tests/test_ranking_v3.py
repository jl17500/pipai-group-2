"""Check ranking separately from the forecasts shown and stored for each product."""
import os
from unittest import TestCase, skipUnless
from unittest.mock import patch

import psycopg

from app import app
from backend.library_api import MATCHER
from model.personalization import Matcher, score_for
from tests.test_library import create_user
from tools.evaluation.cold_start_audit import scenarios


class CategoryRanking(TestCase):
    def setUp(self):
        self.items = [dict(id=pid, category=category, family="fresh", notes=["mint"])
                      for category in ("perfume", "candle") for pid in (category, category + "-other")]
        self.matcher = Matcher(self.items, {})
        self.base = {"perfume": 4.5, "perfume-other": 4.4, "candle": 4.2, "candle-other": 3.8}

    def first(self, scores, matcher=None, **options):
        matcher = matcher or self.matcher
        return matcher.rank(scores, "fresh", None, (), count=1, wildcard=False, **options)[0]

    def test_compare_with_eligible_category_average(self):
        scores = self.base, {}
        self.assertEqual(self.first(scores)["product_id"], "perfume")
        candle = self.first(scores, v3_evidence={})
        self.assertEqual(candle, dict(product_id="candle", predicted_rating=4.2, wildcard=False))
        # Excluding the lower candle removes it from the category average as well.
        self.assertEqual(self.first(scores, v3_evidence={}, blocked={"candle-other"})["product_id"],
                         "perfume")

    def test_personal_feedback_is_not_subtracted_from_the_category(self):
        # Lower both candles by the same amount. Centering on the adjusted
        # scores would cancel this feedback and still put a candle first.
        low = self.base, {"candle": 3.9, "candle-other": 3.5}
        high = self.base, {"candle": 4.5, "candle-other": 4.1}
        self.assertEqual(self.first(low, v3_evidence={})["product_id"], "perfume")
        pick = self.first(high, v3_evidence={})
        self.assertEqual(pick["product_id"], "candle")
        self.assertEqual(pick["predicted_rating"], 4.5)

    def test_evidence_only_breaks_near_ties(self):
        scores = {**self.base, "candle-other": 4.08}, {}
        evidence = {"perfume": (1, .6)}
        self.assertEqual(self.first(scores, v3_evidence=evidence)["product_id"], "perfume")
        self.assertEqual(self.first((self.base, {}), v3_evidence=evidence)["product_id"], "candle")

    def test_exact_ties_ignore_source_order(self):
        other = Matcher(list(reversed(self.items)), {})
        scores = dict.fromkeys(self.base, 4.0), {}
        self.assertEqual(self.first(scores, v3_evidence={}), self.first(scores, other, v3_evidence={}))


@skipUnless(os.getenv("TEST_DATABASE_URL"), "Use disposable PostgreSQL")
class RankingAPI(TestCase):
    def test_rollout_preserves_snapshots_and_swap_scope(self):
        url = os.environ["TEST_DATABASE_URL"]
        quiz = next(scenarios())
        with patch.dict(os.environ, DATABASE_URL=url), patch.dict(app.config, RANKING_V3=False):
            client = app.test_client()
            client.get("/api/profile")
            create_user(client)

            def post(**payload):
                response = client.post("/api/matches", json=payload)
                self.assertEqual(response.status_code, 200, response.data)
                return response.json

            original = post(answers=quiz)
            with patch.dict(app.config, RANKING_V3=True):
                self.assertEqual(client.get("/api/profile").json["matches"], original["matches"])
                revised = post(answers=quiz)
                picks = revised["matches"]
                self.assertNotEqual(original["matches"], picks)
                self.assertEqual(original["estimates"], revised["estimates"])
                with psycopg.connect(url) as db:
                    rows = db.execute("""select product_id, predicted_rating, model_version
                        from suggestions where response_id = (
                            select current_response from profiles where username = %s
                        ) order by shown_rank""", (revised["username"],)).fetchall()
                self.assertEqual([row[0] for row in rows], [p["id"] for p in picks])
                for pid, stars, version in rows:
                    self.assertIn("+ranking-v3", version)
                    expected = score_for(MATCHER.items[pid], (original["estimates"], {}))
                    self.assertAlmostEqual(stars, expected, places=5)
                more = post()["matches"]
                self.assertEqual(more[:5], picks)
                self.assertEqual(len({MATCHER.lines[p["id"]] for p in more}), 10)
                swapped = post(swap=picks[0]["id"])["matches"]
                self.assertEqual(swapped[1:], more[1:])
                self.assertEqual(MATCHER.items[swapped[0]["id"]]["category"],
                                 MATCHER.items[picks[0]["id"]]["category"])
            self.assertEqual(client.get("/api/profile").json["matches"], swapped)
            self.assertEqual(post(answers=quiz)["matches"], original["matches"])
