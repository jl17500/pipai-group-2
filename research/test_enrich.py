import unittest
import importlib.util

if importlib.util.find_spec('sklearn'):
    from enrich import evidence, metadata, profiles
    from hybrid import links


@unittest.skipUnless(importlib.util.find_spec('sklearn'),'install research dependencies')
class EvidenceTests(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(evidence('No rose scent. Shampoo contains coconut oil.')[0],set())
        self.assertIn('lavender',evidence('The fragrance is lavender.')[0])
        self.assertEqual(metadata(dict(title='Vanilla shampoo'),True),({},'child_only'))
        self.assertFalse(metadata(dict(title='Unscented coconut lotion'),False)[0])

    def test_repeated_evidence_before_cutoff(self):
        events=[(t,'a',['rose'],['strong']) for t in (1,3,4)]
        def profile(time):
            return profiles({'a':dict(category='mist')},{'a':({},'child_only')},events,time)['a']
        self.assertFalse(profile(3)['notes'])
        self.assertEqual(profile(4)['notes'],['rose'])
        self.assertIsNone(profile(4)['intensity'])
        self.assertEqual(profile(5)['intensity'],'strong')

    def test_replicated_edges(self):
        class Fit:
            def predict(self,r):
                return .5
        train=[dict(person=i,product=p,parent=p,y=1) for i in range(3) for p in ['a','b']]
        self.assertEqual(links(train[:4],Fit()),{})
        self.assertGreater(links(train,Fit())['a','b'],0)
