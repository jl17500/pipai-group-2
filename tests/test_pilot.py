"""Exercise the invite boundary and immutable forecasts against disposable PostgreSQL."""
import json
import os
import unittest
from unittest.mock import patch

import psycopg
from app import app
from tools.evaluation.cold_start_audit import scenarios
from backend.pilot import digest
from tools.reports.pilot_report import issue, metrics, report


class MetricsTest(unittest.TestCase):
    def test_weight_each_participant_equally(self):
        rows = [dict(member=1, stars=2, live=3), dict(member=2, stars=3, live=3),
                dict(member=2, stars=4, live=4)]
        result = metrics(rows, 'live')
        self.assertEqual(result['mae_stars']['mean'], .5)
        self.assertEqual(result['pair_accuracy']['mean'], 1)


@unittest.skipUnless(os.getenv('TEST_DATABASE_URL'), 'Set TEST_DATABASE_URL')
class PilotTest(unittest.TestCase):
    def setUp(self):
        self.url = os.environ['TEST_DATABASE_URL']
        setting = patch.dict(os.environ, DATABASE_URL=self.url)
        setting.start()
        self.addCleanup(setting.stop)
        self.client = app.test_client()
        with psycopg.connect(self.url) as db:
            self.code, = issue(db,1,True)
            self.mid, = db.execute('select id from pilot_members where token_hash=%s',
                                  (digest(self.code),)).fetchone()
        self.addCleanup(self.remove)

    def remove(self):
        with psycopg.connect(self.url) as db:
            db.execute('delete from pilot_members where id=%s',(self.mid,))

    def post(self,route,**data):
        r = self.client.post('/api/'+route,json=data)
        self.assertIn(r.status_code,(200,204),r.data)
        return r.json if r.data else None

    def test_cohort_and_exposure(self):
        self.assertNotIn('pilotTag',self.client.get('/api/profile').json)
        self.assertEqual(self.client.post('/api/pilot/events', json={'events':[{}]}).status_code,400)
        tag=self.post('pilot/join',code=self.code)['pilotTag']
        other=app.test_client()
        self.assertEqual(other.post('/api/pilot/join',json={'code':self.code}).status_code,400)
        self.assertEqual(self.post('pilot/join',code=self.code)['pilotTag'],tag)
        from tests.test_library import create_user
        create_user(self.client)
        self.post('matches', answers=next(scenarios()))
        pid='B0C4CG4NCZ'
        e=dict(key='1'*32,kind='score_seen',id=pid)
        self.post('pilot/events',tag=tag,events=[e,e])
        self.assertEqual(self.client.post('/api/pilot/events',json={
            'tag':tag,'events':[dict(e,query='private text')]}).status_code,400)
        self.post('rate',id=pid,stars=1.5,source='log')
        self.post('rate',id=pid,stars=5)
        self.post('rate',id=pid,stars=None)
        self.post('rate',id=pid,stars=4)
        self.post('rate',id='care-4439539646534',stars=3.5)
        with psycopg.connect(self.url) as db:
            self.assertEqual(db.execute("select count(*) from pilot_events where member=%s and kind='score_seen'",
                                        (self.mid,)).fetchone()[0],1)
            rows=db.execute("""select stars,prior_count,exposed,live,candidate,popularity from pilot_outcomes
                               where member=%s order by recorded_at""",(self.mid,)).fetchall()
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0][:3],(1.5,0,True))
            self.assertTrue(all(v is not None for v in rows[0][3:]))
            self.assertEqual(rows[1][1],1)
            self.assertIsNone(rows[1][-1])
            self.assertIsNone(db.execute("""select 1 from shelf s join pilot_members m on m.profile_id=s.profile_id
                                            where m.id=%s and s.comparison is not null""", (self.mid,)).fetchone())
        with psycopg.connect(self.url) as db:
            data=report(db,True)
            self.assertGreaterEqual(data['performance']['with_quiz'],2)
            self.assertNotIn(self.code,json.dumps(data))
        with psycopg.connect(self.url) as db:
            before=report(db)['performance']['first_ratings']
        self.remove()
        with psycopg.connect(self.url) as db:
            self.assertEqual(report(db)['performance']['first_ratings'],before)
        self.assertNotIn('pilotTag',self.client.get('/api/profile').json)

    def test_guest_without_quiz_and_expiration(self):
        self.post('pilot/join',code=self.code)
        self.post('rate',id='B0C4CG4NCZ',stars=4.5)
        with psycopg.connect(self.url) as db:
            self.assertEqual(db.execute("select candidate,live from pilot_outcomes where member=%s",
                                        (self.mid,)).fetchone(),(None,None))
            db.execute('update pilot_members set expires=now() where id=%s',(self.mid,))
        self.assertNotIn('pilotTag',self.client.get('/api/profile').json)
