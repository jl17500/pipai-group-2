import importlib.util
import unittest

if importlib.util.find_spec('sklearn'):
    import numpy as np
    from dislike import enrich, tune
    from note_ranking import detailed, notes, split_rank


@unittest.skipUnless(importlib.util.find_spec('sklearn'), 'install research dependencies')
class NoteTests(unittest.TestCase):
    def test_scoped_complaint(self):
        self.assertIn('negatedpreference',enrich("i don't like the scent"))
        self.assertNotIn('negatedpreference',enrich("i don't like the pump"))
        self.assertIn('negatedissue',enrich("the smell isn't too strong"))
        self.assertIn('odorfighting',enrich('stops body odor'))

    def test_minimum_support(self):
        self.assertEqual(tune(np.full(99,.80),np.array(['dislike']*99)),.85)
        self.assertEqual(tune(np.full(100,.80),np.array(['like']*11+['dislike']*89)),.85)

    def test_no_review_derived_notes(self):
        item=dict(name='Lemon conditioner', category='conditioner',notes=['rose'],variant_scent='lavender')
        self.assertEqual(notes(item,'Vanilla'),{'lemon','vanilla'})
        self.assertEqual(notes(dict(item,asin='C'),'Vanilla'),set())
        encoded=detailed(dict(item,tokens={'lemon'}))
        self.assertIn('interaction:conditioner:lemon',encoded)
        self.assertNotIn('note:rose',encoded)

    def test_only_past_history(self):
        rows=[dict(person='a',parent=str(i),timestamp=i+1) for i in range(7)]
        self.assertFalse(split_rank(rows[:6]))
        _,history,targets=split_rank(rows)[1970][0]
        self.assertEqual(len(targets),6)
        self.assertLess(history[-1]['timestamp'],targets[0]['timestamp'])
        self.assertFalse(split_rank([dict(r,timestamp=1) for r in rows]))
