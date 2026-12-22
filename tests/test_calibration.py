"""Guard personal calibration and the separate, retrospective Step 2 replay."""
import unittest

from model.calibration import calibrated_prediction
from tools.evaluation.scent_calibration import replay
from tools.reports.model_comparison import LEGACY_MODELS, MODELS, comparison_table, summarize


class CalibrationTest(unittest.TestCase):
    def test_caps_each_error_before_shrinking(self):
        self.assertEqual(calibrated_prediction(4, []), (4, 0))
        self.assertEqual(calibrated_prediction(4, [(.5, 5)]), (3.75, 1))
        self.assertEqual(calibrated_prediction(4, [(.5, 5), (4, 3.5)]), (3.9, 2))
        self.assertEqual(calibrated_prediction(4, [(5, 1)] * 41), (4.93, 41))
        for stars, score, expected in [(5, 4.5, 3.13), (4, 4.5, 2.87)]:
            self.assertEqual(calibrated_prediction(3, [(stars, score)]), (expected, 1))

    def test_bounds_and_unusable_pairs(self):
        self.assertEqual(calibrated_prediction(4.9, [(5, .5)]), (5, 1))
        self.assertEqual(calibrated_prediction(.6, [(.5, 5)]), (.5, 1))
        invalid = [None, float("nan"), float("inf"), 0, 5.1, "4", True]
        for bad in invalid:
            self.assertEqual(calibrated_prediction(3.7, [(bad, 4), (4, bad)]), (3.7, 0))
            self.assertEqual(calibrated_prediction(bad, [(4, 5)]), (None, 0))

    def test_current_comparison_uses_five_frozen_scores(self):
        row = dict(member=1, product="a", stars=3, live=4, quiz_only=4, no_amazon=3.5,
                   popularity=4, calibrated=3.6, calibrated_count=3, prior_count=4,
                   category="wash", source="log", suggested=False)
        rows = [row, dict(row, member=2, popularity=None), dict(row, member=3, calibrated=None)]
        stats = summarize(rows, paired=True)
        self.assertEqual(MODELS, ("live", "quiz_only", "no_amazon", "popularity", "calibrated"))
        self.assertEqual((len(stats["errors"]), stats["people"], stats["ratings"]), (5, 1, 1))
        table = "\n".join(comparison_table(rows))
        self.assertIn("3+ (primary) | 3 | 1 | 1", table)
        self.assertIn("3+ · no public score required | 3 | 2 | 2", table)
        self.assertIn("Live vs capped · 3+ usable pairs | 3 | 2 | 2", table)
        self.assertIn("No five-way", " ".join(comparison_table([rows[1]])))

    def test_seven_way_requires_all_seven_and_preserves_pairwise_coverage(self):
        row = dict(member=1, product="a", stars=3, live=4, candidate=3, quiz_only=4,
                   no_amazon=3.5, popularity=4, ensemble=3.7, calibrated=3.6, calibrated_count=3,
                   category="wash", source="log", suggested=False, prior_count=4)
        rows = [row, dict(row, member=2, popularity=None), dict(row, member=3, calibrated=None),
                dict(row, member=4, calibrated_count=1)]
        stats = summarize(rows, models=(*LEGACY_MODELS, "calibrated"), paired=True)
        self.assertEqual((len(stats["errors"]), stats["people"], stats["ratings"]), (7, 2, 2))
        self.assertEqual(stats["calibrated_delta"]["mean"], -.4)
        table = "\n".join(comparison_table(rows))
        self.assertIn("3+ (primary) | 4 | 2 | 2", table)
        self.assertIn("3+ · no public score required | 4 | 3 | 3", table)
        self.assertIn("Live vs capped · 3+ usable pairs | 3 | 2 | 2", table)
        self.assertIn("Capped personal minus live error -0.400 stars", table)
        self.assertIn("No seven-way", " ".join(comparison_table([rows[1]])))


class ScentReplayTest(unittest.TestCase):
    @staticmethod
    def record(n, stars, *, quiz=1, member="a", live=4, policy="v1", **kwargs):
        snap = dict(stars=stars, prior_count=n, quiz_only=4.5, no_amazon=4, **kwargs)
        return member, n, policy, quiz, live, snap

    def test_quiz_calibration_ignores_public_scores_live_and_current_label(self):
        first = self.record(0, 1)
        second = self.record(1, 5)
        a, b = replay([first, second])
        self.assertEqual((a["scent_only"], a["capped_replay"]), (4.5, 4))
        self.assertEqual((b["scent_only"], b["capped_replay"]), (4.25, 3.75))
        self.assertTrue(b["after_dislike"])
        changed = [self.record(0, 1, live=1, popularity=2), self.record(1, .5, live=2, popularity=5)]
        self.assertEqual([r["scent_only"] for r in replay(changed)], [4.5, 4.25])

    def test_incomplete_histories_and_ambiguous_times_stop_that_account_only(self):
        first, second = self.record(0, 1), self.record(1, 5)
        other = self.record(0, 5, member="b")
        for tail in ([self.record(2, 4)], [second, second], [self.record(1, 4, quiz=2)],
                     [self.record(1, 4, policy="v2")]):
            rows = list(replay([first, *tail, other]))
            self.assertEqual([r["member"] for r in rows], ["a", "b"])
            self.assertFalse(rows[-1]["after_dislike"])
            self.assertEqual(rows[-1]["scent_only"], 4.5)
