import os
import unittest
from unittest.mock import patch
import psycopg
from app import app
from tools.evaluation.cold_start_audit import scenarios
from backend.library_api import MATCHER, PREFERENCES, ensure_tables, answers_for
from model.quiz_preferences import RANKS, REFERENCE, tied_families


def payload(**changes):
    row = next(scenarios())
    return {**{k: row[k] for k in RANKS},
            'preferences': dict(dict(mode="rank", avoid={}, strength="any", lean=None), **changes)}


class Options(unittest.TestCase):
    def test_neutral_and_classic(self):
        classic = next(scenarios())
        self.assertEqual(PREFERENCES.parse(classic), classic)
        self.assertEqual(MATCHER.scores(classic, []), MATCHER.scores(PREFERENCES.parse(payload()), []))

    def test_constraints(self):
        excluded = PREFERENCES.excluded({'avoid': {'shampoo':['vanilla']}})
        self.assertTrue(excluded)
        self.assertTrue(all(MATCHER.items[pid]['category']=='shampoo' for pid in excluded))
        self.assertTrue(any(p['category']=='perfume' and 'vanilla' in p['notes'] and p['id'] not in excluded
                            for p in MATCHER.items.values()))
        self.assertTrue(excluded < PREFERENCES.excluded({'avoid': {'all':['vanilla']}}))
        strong = PREFERENCES.excluded({'strength':'subtle'})
        self.assertTrue(strong)
        self.assertEqual({'candle'}, {MATCHER.items[pid]['category'] for pid in strong})
        self.assertEqual(strong,set(PREFERENCES.priority({'strength':'bold'})))
        self.assertFalse(PREFERENCES.excluded({'strength':'bold'}))

    def test_bad_preferences(self):
        for invalid in ({'mode':'x'}, {'avoid': {'unknown':[]}}, {'avoid': {'all':'rose'}},
                        {'avoid': {'perfume':['fake']}}, {'strength':2}, {'lean':'unknown'}):
            with self.assertRaises(ValueError):
                PREFERENCES.parse(payload(**invalid))
        with self.assertRaises(ValueError):
            PREFERENCES.parse(dict(payload(),gender="Female"))
        with self.assertRaises(ValueError):
            PREFERENCES.parse(dict(payload(),scent_leather=True))

    def test_replay_and_pilot_breakdown(self):
        from tools.evaluation.quiz_replay import replay
        from tools.reports.pilot_report import summarize, brief
        row = payload()
        fields = [None]*4 + [row[k] for k in RANKS]
        item = next(iter(MATCHER.items))
        result = replay([("guest",item,4,1,1,1,*fields)])
        self.assertEqual(result["quiz_only"]["ratings"], 1)
        outcomes = [dict(response_id=1, member=i, stars=4, live=4, category="perfume",
                         prior_count=0, exposed=False, candidate=3, popularity=None,
                         live_version="v2"+suffix, candidate_version="x")
                    for i,suffix in enumerate(["","+scent-first-1-rank","+scent-first-1-pairs"])]
        data = dict(cohort="TEST", **summarize(3, [], outcomes))
        self.assertEqual(set(data["performance"]["quiz_formats"]), {"classic","rank","pairs"})
        self.assertIn("Quiz format · pairs", brief(data))

    def test_ambiguous_only(self):
        for row in scenarios():
            ties = tied_families(row)
            short = {k:row[k] for k in RANKS}
            short['preferences'] = payload(lean=ties[-1])['preferences']
            if len(ties)>1:
                PREFERENCES.parse(short)
            else:
                with self.assertRaises(ValueError):
                    PREFERENCES.parse(short)


@unittest.skipUnless(os.environ.get('TEST_DATABASE_URL'),'Use disposable PostgreSQL')
class Storage(unittest.TestCase):
    def test_retake_and_history(self):
        url=os.environ['TEST_DATABASE_URL']
        with patch.dict(os.environ, DATABASE_URL=url), app.test_client() as user:
            from tests.test_library import create_user
            user.get('/api/profile')
            create_user(user)
            def post(**body):
                response=user.post('/api/matches',json=body)
                self.assertEqual(response.status_code,200,response.data)
                return response.json
            old = post(answers=next(scenarios()))
            self.assertNotIn('preferences',old)
            raw = payload(mode="pairs",avoid={'all':['vanilla','musk']},strength='subtle')
            current = post(answers=raw)
            self.assertEqual(current['preferences'],raw['preferences'])
            blocked = set(current['excludedIds'])
            self.assertTrue(blocked)
            first=current['matches'][0]['id']
            for result in (current,post(swap=first),post(),user.get('/api/profile').json):
                self.assertFalse(blocked.intersection(p['id'] for p in result['matches']))
            pid=result['matches'][0]['id']
            self.assertEqual(user.post('/api/rate',json={'id':pid,'stars':3.5}).status_code,200)
            from backend.library_api import digest, COOKIE
            with psycopg.connect(url) as db:
                ensure_tables(db)
                rid, = db.execute('select current_response from profiles p join profile_sessions s on s.profile_id=p.id where token_hash=%s',
                                 (digest(user.get_cookie(COOKIE).value),)).fetchone()
                stored = db.execute('select gender,age_range,employment,wear_frequency from survey_responses where id=%s',(rid,)).fetchone()
                self.assertEqual(stored,(None,)*4)
                self.assertEqual(answers_for(db,rid),{**REFERENCE,**raw})
                version, = db.execute('select prediction_version from shelf where prediction_response_id=%s',(rid,)).fetchone()
                self.assertIn('scent-first-1-pairs',version)
            self.assertNotIn('preferences',post(answers=next(scenarios())))
