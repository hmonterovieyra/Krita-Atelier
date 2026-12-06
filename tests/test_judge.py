"""The quality judge's pure part: one score from a variant's measures, and the ranking."""
import unittest

from krita_atelier.workbench import judge


class ScoreTest(unittest.TestCase):
    def test_a_perfect_variant_scores_100_and_a_bad_one_0(self):
        self.assertEqual(judge.score({"identity": 0.9, "seam": 0.0, "drift": 0.0}), 100)
        self.assertEqual(judge.score({"identity": 0.1, "seam": 0.5, "drift": 0.5}), 0)

    def test_identity_weighs_most_when_there_is_a_face(self):
        same = judge.score({"identity": 0.8, "seam": 0.04, "drift": 0.05})
        other = judge.score({"identity": 0.3, "seam": 0.0, "drift": 0.0})
        self.assertGreater(same, other)

    def test_without_a_face_seam_and_drift_decide(self):
        clean = judge.score({"identity": None, "seam": 0.01, "drift": 0.01})
        seamy = judge.score({"identity": None, "seam": 0.06, "drift": 0.01})
        self.assertGreater(clean, seamy)
        self.assertLessEqual(clean, 100)

    def test_rank_puts_the_best_first_and_keeps_order_on_ties(self):
        measures = [{"identity": 0.4, "seam": 0.0, "drift": 0.0},
                    {"identity": 0.85, "seam": 0.0, "drift": 0.0},
                    {"identity": 0.4, "seam": 0.0, "drift": 0.0}]
        order = judge.rank(measures)
        self.assertEqual([i for i, _ in order], [1, 0, 2])
        self.assertEqual(order[0][1], judge.score(measures[1]))

    def test_wrong_measures_say_so(self):
        with self.assertRaises(ValueError):
            judge.score({"identity": 0.5, "seam": 0.0})
        with self.assertRaises(ValueError):
            judge.score({"identity": 0.5, "seam": -0.1, "drift": 0.0})
