import unittest
import importlib.util

if importlib.util.find_spec('sklearn'):
    from compare_history import CUTOFF, partition, personal, features
    from local_sentiment import polarity, predict
    from sentiment_audit import safe


@unittest.skipUnless(importlib.util.find_spec('sklearn'), 'install research dependencies')
class ExperimentTests(unittest.TestCase):
    def test_target_never_a_proxy(self):
        def row(u,t,p):
            return dict(person=u,timestamp=CUTOFF+t,parent=p,polarity='like')
        real=[dict(row('a',1,'future'),previous_inferred_rating=4),dict(row('b',-1,'base'),previous_inferred_rating=4)]
        extra=[row('a',-1,'past'),row('a',0,'cutoff'),row('b',4,'future2')]
        train,test,profiles=partition(real,extra)
        self.assertEqual([r['parent'] for r in train],['base'])
        self.assertEqual([r['parent'] for r in test],['future'])
        self.assertEqual([r['parent'] for r in profiles['a']],['past'])

    def test_history_guards(self):
        class Fixed:
            def predict(self,r):
                return .6
        r=dict(product='p',timestamp=5,parent='a',weight=1,y=1)
        for h in [dict(r,timestamp=4),dict(r,parent='b')]:
            with self.assertRaises(ValueError):
                personal(Fixed(),r,[h],{'p':{'sweet'}})

    def test_abstain(self):
        class Example:
            import numpy as np
            classes_=np.array(['like','dislike','unclear'])
            def predict_proba(self,texts):
                return self.np.array([[.85,.10,.05],[.12,.83,.05],[.01,.01,.98],[.02,.95,.03]])
        self.assertEqual([x[0] for x in predict(Example(),['a']*4)],['like','abstain','abstain','dislike'])
        self.assertEqual([polarity(r) for r in ['',1,2,3,4,5]],['unclear','dislike','dislike','unclear','like','like'])

    def test_no_review_features(self):
        original=dict(name='Lemon body wash',category='wash')
        self.assertEqual(features(original),features(dict(original,stars=5,shares={'woody':1},scent_rating=3)))
        self.assertTrue(safe(' =FORMULA()').startswith("'"))
