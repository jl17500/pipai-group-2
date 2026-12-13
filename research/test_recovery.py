import gzip
import io
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from history_check import evaluate
from reconcile import normalized, possible_links
from recover_reviews import extract
from resample import Review, compare, count_people, opinion


class RecoveryTests(unittest.TestCase):
    def test_catalog_shares(self):
        def item(value, unscented=False):
            return dict(is_unscented=unscented, shares=dict(fresh=value, woody=0, floral=0, sweet=0))
        self.assertEqual(normalized(item(0, True)), (None, 'unscented'))
        self.assertEqual(normalized(item(0)), (None, 'missing family'))
        self.assertEqual(normalized(item(.999))[0]['fresh'], 1)
        self.assertIsNone(normalized(item(1.1))[0])

    def test_variant_collisions(self):
        def leads(a,b,cat):
            base = dict(id='id',brand='Brand',category=cat,url='url')
            remote = dict(base,name=b,variant_scent=None,asin='C',parent_asin='P',is_unscented=False,
                          sibling_rows=1)
            return list(possible_links([dict(base,name=a)],[remote],{}))
        self.assertFalse(leads('Cheirosa 62','Cheirosa 39','mist'))
        self.assertFalse(leads('Original Liquid Laundry Detergent','Original liquid fabric softener','laundry'))
        self.assertFalse(leads('Original Powder Laundry Detergent','Original Liquid Laundry Detergent','laundry'))
        self.assertTrue(leads('Original Powder Laundry Detergent','Original Powder Laundry Detergent','laundry'))

    def test_private_scan(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            with ZipFile(folder/'in.zip','w') as z:
                z.writestr('data/processed/step1/products_parents.csv','parent_asin\nP\n')
            inputs = [dict(user_id='never-write-this',rating=1,text=t,asin='CH',parent_asin='P',timestamp=i)
                      for i,t in enumerate(['I love the scent. Bad bottle.', 'Bad bottle.'])]
            stream = io.BytesIO(b''.join(json.dumps(row).encode()+b'\n' for row in inputs))
            extract(stream,folder/'in.zip',folder,'sample')
            with gzip.open(folder/'sample.jsonl.gz','rt') as f:
                body = f.read()
            self.assertNotIn('never-write-this',body)
            self.assertNotIn('Bad bottle',body)
            self.assertEqual(json.loads(body)[-1],['I love the scent.'])

    def test_conservative_language(self):
        self.assertEqual(opinion(['I love the smell!'])[0],'positive')
        self.assertEqual(opinion(['I do not like the scent.'])[0],'negative')
        self.assertEqual(opinion(['I wish it smelled nice.'])[0],'')
        self.assertEqual(opinion(['I love the scent!', 'It smells awful.'])[0],'')
        self.assertEqual(opinion(['Smells amazing but dried my hair.'])[0],'')
        self.assertEqual(opinion(['I did not love the scent.'])[0],'')

    def test_history_equal_budget(self):
        rows = [Review(uid+p,uid,p,p,p,p,1,help,10,'text','',None)
                for uid,p,help in [('a','1',100),('b','2',100),('c','1',1),('c','2',1)]]
        helpful, history = compare(rows,cap=1)
        self.assertEqual(count_people(helpful,set())['repeat'],0)
        self.assertEqual(count_people(history,set())['repeat'],1)
        self.assertEqual({r.parent for r in history},{'1','2'})
        self.assertEqual(len(history),len(helpful))
        for r in rows:
            r.rating = 4
        self.assertEqual([r.uid for r in compare(rows[::-1],cap=1)[1]],['c','c'])

    def test_future_cannot_change_prior(self):
        def row(uid,product,ts,y):
            return dict(person=uid,product=product,parent=product,category='wash',
                        timestamp=ts,previous_inferred_rating=y)
        data = [row('a','X',1,5),row('a','Y',2,5),row('a','Z',3,1)]
        families = dict(X={'fresh'},Y={'fresh'},Z={'woody'})
        result = evaluate(data,families)
        self.assertEqual(result['popularity_credit'],.5)
        self.assertEqual(result['title_history_credit'],1)
        self.assertEqual(evaluate(data+[row('b','Z',2,5),row('b','Y',3,1)],families),result)
