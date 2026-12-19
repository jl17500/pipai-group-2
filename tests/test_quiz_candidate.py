"""Safety properties for the optional quiz predictor and historical compatibility."""
import unittest
from backend.library_api import CATALOG, MIXES
from model.quiz_candidate import QuizCandidate, dot, signals
from model.personalization import score_for
from tests.test_recommendations import answers


class CandidateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = QuizCandidate(CATALOG, MIXES)
        cls.quiz = answers([1,2,3,4], "Prefer not to say")

    def test_existing_quiz_and_unchanged_own_score(self):
        model = self.model
        source = 'care-4439539646534'
        base, _ = model.scores(self.quiz, [])
        self.assertEqual(set(base), set(model.items))
        negative = {'id':source, 'stars':1}
        positive = {'id':source, 'stars':5}
        _, changed = model.scores(self.quiz, [negative])
        self.assertNotIn(source, changed)
        self.assertNotIn('care-tide-original', changed)
        self.assertTrue(changed)
        self.assertEqual(changed,model.scores(self.quiz,[negative,positive])[1])
        self.assertEqual(model.scores(None, []), ({}, {}))

    def test_serving_matches_offline_and_does_not_use_age_or_gender_for_stars(self):
        model = self.model
        q = self.quiz
        ratings = [dict(id=p, stars=y) for p,y in [('B0C4CG4NCZ',5),
                   ('care-tide-original',1), ('care-4439539646534',4)]]
        scores = model.scores(q, ratings)
        self.assertEqual(scores, model.scores(dict(q,gender='Male',age_range='Over 35'),ratings))
        errors = {r['id']:r['stars']-scores[0][r['id']] for r in ratings}
        for pid in list(model.items)[::27]:
            prior = round(dot(model.weights['prior'], model.inputs(pid, signals(q))),2)
            expected = prior + dot(model.weights['feedback'], model.feedback(pid, errors))
            self.assertEqual(score_for(model.items[pid],scores),round(max(.5,min(5.,expected)),2))

    def test_same_family_different_notes(self):
        q = dict(self.quiz,scent_coconut=1,scent_clean_linen=4)
        other = dict(self.quiz,perfume_vanilla_tonka=1,perfume_bergamot_lemon=4)
        self.assertEqual(signals(q)[0],signals(other)[0])
        coconut, vanilla = [next(p for p in CATALOG if p['name']==name)
                             for name in ('Creamy Coconut Body Oil','Vanilla Bean Body Oil')]
        for quiz,first,second in [(q,coconut,vanilla),(other,vanilla,coconut)]:
            scores = self.model.scores(quiz,[])
            self.assertGreater(score_for(first,scores),score_for(second,scores))


class SavedQuizTest(unittest.TestCase):
    def test_model_switch_keeps_saved_answers_and_first_prediction(self):
        import os
        from unittest.mock import patch
        from app import app
        from model.personalization import Matcher
        if not os.getenv("TEST_DATABASE_URL"):
            self.skipTest("Set TEST_DATABASE_URL to a disposable database")
        with patch.dict(os.environ, DATABASE_URL=os.environ["TEST_DATABASE_URL"]):
            client = app.test_client()
            from tests.test_library import create_user
            client.get("/api/profile")
            create_user(client)
            q = answers([1, 2, 3, 4], "Prefer not to say")
            with patch("backend.library_api.MATCHER", Matcher(CATALOG, MIXES)):
                before = client.post("/api/matches", json={"answers": q}).get_json()
                first = client.post("/api/rate", json={"id": "care-tide-original", "stars": 3}).get_json()
            with patch("backend.library_api.MATCHER", QuizCandidate(CATALOG, MIXES)):
                after = client.get("/api/profile").get_json()
            self.assertEqual(before["firstChoices"], after["firstChoices"])
            self.assertEqual(before["family"], after["family"])
            self.assertEqual([p["id"] for p in before["matches"]], [p["id"] for p in after["matches"]])
            self.assertEqual(first["ratings"][0]["firstPrediction"], after["ratings"][0]["firstPrediction"])
            self.assertNotEqual(before["estimates"]["care-tide-original"], after["estimates"]["care-tide-original"])
