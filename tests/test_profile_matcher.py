from itertools import permutations
from statistics import mean
import unittest

from backend.library_api import CATALOG, MIXES, KEYS
from model.scent_profile import adapt, app_vector, similarity
from model.profile_matcher import ProfileMatcher
from model.personalization import Matcher, clipped
from model.survey_model import GRIDS, ABOUT_YOU, person_features, predict_rating
from tools.evaluation.quiz_replay import quiz_prior, replay


def quiz():
    return {**{k:v[0] for k,v in ABOUT_YOU.items()},
            **{f'{g}_{o}':i for g,opts in GRIDS.items() for i,o in enumerate(opts,1)}}


class Profiles(unittest.TestCase):
    def test_opposite_preferences(self):
        vanilla=app_vector(dict(notes=['vanilla']))
        other=app_vector(dict(notes=['lemon']))
        self.assertEqual(similarity(vanilla,other),0.)
        history=[('perfume',vanilla,2,1),('shampoo',vanilla,-2,1)]
        self.assertGreater(adapt(3,'perfume',vanilla,history),3)
        self.assertLess(adapt(3,'shampoo',vanilla,history),3)
        self.assertEqual(adapt(3,'lotion',vanilla,history),3)
        self.assertLess(abs(adapt(3,'shampoo',other,history)-3),abs(adapt(3,'shampoo',vanilla,history)-3))

    def test_preserves_quiz_and_edits(self):
        m=ProfileMatcher(CATALOG,MIXES)
        answers=quiz()
        self.assertEqual(m.scores(answers,[]),Matcher(CATALOG,MIXES).scores(answers,[]))
        pid='care-4439539646534'
        low={'id':pid,'stars':1}
        high={'id':pid,'stars':5}
        self.assertEqual(m.scores(answers,[low,high]),m.scores(answers,[low]))
        self.assertNotIn(pid,m.scores(answers,[high])[1])
        self.assertFalse(m.scores(answers,[])[1])

    def test_neutral_rank(self):
        m=Matcher(CATALOG,MIXES)
        item=next(p for p in CATALOG if 'mix' in p)
        category,shares=MIXES[item['mix']]
        for g,opts in GRIDS.items():
            preds=[]
            for ranks in permutations(range(1,5)):
                answers=quiz()
                answers.update({f'{g}_{o}':v for o,v in zip(opts,ranks)})
                preds.append(predict_rating(person_features(answers),category,shares))
            self.assertEqual(quiz_prior(m,item['id'],quiz(),g),clipped(mean(preds)))

    def test_excludes_future_edits(self):
        fields=[quiz()[k] for k in KEYS]
        a,b=CATALOG[0]['id'],CATALOG[1]['id']
        result=replay([('user',a,5,4,1,1,*fields),('user',b,1,3,2,1,*fields)])
        self.assertEqual(result['existing_history']['ratings'],0)
        self.assertEqual(result['experimental_history']['ratings'],0)
        self.assertEqual(result['quiz_only']['profiles'],1)
        result=replay([('user',a,5,1,1,1,*fields),('user',b,1,3,2,1,*fields)])
        self.assertEqual(result['existing_history']['ratings'],1)
        self.assertEqual(result['experimental_history']['ratings'],1)
