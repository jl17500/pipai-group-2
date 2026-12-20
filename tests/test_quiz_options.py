import os
import unittest
from unittest.mock import patch
import psycopg
from app import app
from tools.evaluation.cold_start_audit import scenarios
from backend.library_api import MATCHER, PREFERENCES, answers_for
from model.quiz_preferences import RANKS, REFERENCE, tied_families
from model.personalization import LABELS


def payload(**changes):
    row = next(scenarios())
    return {**{k: row[k] for k in RANKS},
            'preferences': dict(dict(mode="rank", avoid={}, strength="any", lean=None), **changes)}


class Options(unittest.TestCase):
    def test_neutral_and_classic(self):
        classic = next(scenarios())
        self.assertEqual(PREFERENCES.parse(classic), classic)
        self.assertEqual(MATCHER.scores(classic, []), MATCHER.scores(PREFERENCES.parse(payload()), []))

    def test_perfume_style_is_a_filter_only(self):
        baseline = MATCHER.scores(PREFERENCES.parse(payload()), [])
        for style, allowed in {
            'any': {'for women', 'for men', 'for women and men'},
            'unisex': {'for women and men'},
            'feminine': {'for women', 'for women and men'},
            'masculine': {'for men', 'for women and men'},
            'feminine-only': {'for women'},
            'masculine-only': {'for men'},
        }.items():
            with self.subTest(style=style):
                answers = PREFERENCES.parse(payload(perfumeStyle=style))
                self.assertEqual(answers['gender'], REFERENCE['gender'])
                self.assertEqual(MATCHER.scores(answers, []), baseline)
                blocked = PREFERENCES.excluded(answers['preferences'])
                expected = {pid for pid, item in MATCHER.items.items()
                            if item['category'] == 'perfume' and LABELS[pid] not in allowed}
                self.assertEqual(blocked, expected)

    def test_optional_profile_is_validated_and_never_used_for_scores(self):
        base = PREFERENCES.parse(payload())
        for profile in ({'gender': 'Woman'}, {'gender': 'Man', 'age_range': '21-24'},
                        {'gender': 'Nonbinary', 'employment': 'Other', 'wear_frequency': 'Every day'}):
            answers = PREFERENCES.parse(dict(payload(), demographics=profile))
            self.assertEqual({k: answers[k] for k in REFERENCE}, REFERENCE)
            self.assertEqual(MATCHER.scores(answers, []), MATCHER.scores(base, []))
        for invalid in ([], None, {'age_range': 22}, {'gender': 'fake'}, {'notes': 'x'}, {'gender': []}):
            with self.assertRaises(ValueError):
                PREFERENCES.parse(dict(payload(), demographics=invalid))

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
                        {'avoid': {'perfume':['fake']}}, {'strength':2}, {'lean':'unknown'},
                        {'perfumeStyle': 'other'}, {'perfumeStyle': []}, {'perfumeStyle': None}):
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
    def test_optional_profile_is_private_and_survives_explicit_guest_import(self):
        from tests.test_library import create_user
        url = os.environ['TEST_DATABASE_URL']
        with patch.dict(os.environ, DATABASE_URL=url), app.test_client() as user:
            user.get('/api/profile')
            account = create_user(user)
            baseline = user.post('/api/matches', json={'answers': payload()}).json
            user.post('/api/logout', json={})
            user.get('/api/profile')
            raw = dict(payload(), demographics={'gender': 'Woman', 'age_range': '21-24'})
            guest = user.post('/api/matches', json={'answers': raw}).json
            self.assertTrue(guest['resultsLocked'])
            ready = user.post('/api/login', json=dict(account, useQuiz=True)).json
            for result in (guest, ready, user.get('/api/profile').json):
                self.assertNotIn('demographics', result)
                self.assertNotIn('gender', result)
                self.assertNotIn('demographics', result.get('preferences', {}))
            self.assertEqual(ready['matches'], baseline['matches'])
            with psycopg.connect(url) as db:
                stored = db.execute("""select q.gender, q.age_range, q.employment, q.wear_frequency
                    from profiles p join survey_responses q on q.id=p.current_response
                    where p.username=%s""", (account['username'],)).fetchone()
                self.assertEqual(stored, ('Woman', '21-24', None, None))

    def test_edit_style_after_signup_preserves_quiz_and_ratings(self):
        from tests.test_library import create_user
        url = os.environ['TEST_DATABASE_URL']
        with patch.dict(os.environ, DATABASE_URL=url), app.test_client() as user:
            user.get('/api/profile')
            # A pre-feature quiz can be updated without answering it again.
            raw = payload(avoid={'shampoo': ['vanilla']})
            user.post('/api/matches', json={'answers': raw})
            self.assertEqual(user.post('/api/matches', json={'perfumeStyle': 'unisex'}).status_code, 403)
            account = create_user(user)
            original = user.get('/api/profile').json
            ids = [p['id'] for p in original['matches']]
            perfume = next(pid for pid in ids if MATCHER.items[pid]['category'] == 'perfume')
            style = 'masculine-only' if LABELS[perfume] == 'for women and men' else 'unisex'
            rated = user.post('/api/rate', json={'id': perfume, 'stars': 4}).json
            for bad in ({'perfumeStyle': []}, {'perfumeStyle': 'any', 'swap': perfume}):
                self.assertEqual(user.post('/api/matches', json=bad).status_code, 400)
            changed = user.post('/api/matches', json={'perfumeStyle': style}).json
            self.assertEqual(changed['ratings'], rated['ratings'])
            self.assertEqual(changed['preferences'], dict(raw['preferences'], perfumeStyle=style))
            self.assertEqual(changed['estimates'], rated['estimates'])
            blocked = set(changed['excludedIds'])
            self.assertTrue(set(original['excludedIds']) < blocked)
            self.assertIn(perfume, blocked)
            self.assertEqual(len(changed['matches']), 5)
            for before, after in zip(ids, changed['matches']):
                if before not in blocked:
                    self.assertEqual(before, after['id'])
            self.assertEqual(user.get('/api/profile').json['matches'], changed['matches'])
            replacement = changed['matches'][ids.index(perfume)]['id']
            self.assertEqual(MATCHER.items[replacement]['category'], 'perfume')
            for state in (changed, user.post('/api/matches', json={'swap': replacement}).json,
                          user.post('/api/matches', json={}).json):
                self.assertFalse(blocked.intersection(m['id'] for m in state['matches']))
            cleared = user.post('/api/matches', json={'perfumeStyle': 'any'}).json
            self.assertEqual(cleared['excludedIds'], original['excludedIds'])
            self.assertEqual(cleared['matches'], state['matches'])
            with psycopg.connect(url) as db:
                rows = db.execute("""select q.preferences, q.gender, q.initial_result
                    from survey_responses q join profiles p on p.id=q.visitor_id
                    where p.username=%s""", (account['username'],)).fetchall()
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0][:2], (raw['preferences'], None))
                self.assertEqual([m['id'] for m in rows[0][2]['matches']], ids)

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
            raw = payload(mode="pairs",avoid={'all':['vanilla','musk']},strength='subtle',
                          perfumeStyle='feminine')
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
                rid, = db.execute('select current_response from profiles p join profile_sessions s on s.profile_id=p.id where token_hash=%s',
                                 (digest(user.get_cookie(COOKIE).value),)).fetchone()
                stored = db.execute('select gender,age_range,employment,wear_frequency from survey_responses where id=%s',(rid,)).fetchone()
                self.assertEqual(stored,(None,)*4)
                self.assertEqual(answers_for(db,rid),{**REFERENCE,**raw})
                version, = db.execute('select prediction_version from shelf where prediction_response_id=%s',(rid,)).fetchone()
                self.assertIn('scent-first-1-pairs',version)
            self.assertNotIn('preferences',post(answers=next(scenarios())))
