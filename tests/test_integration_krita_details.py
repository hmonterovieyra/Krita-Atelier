"""The face, hand and foot enhancer inside the real Krita (fake engine).

Skipped unless ATELIER_KRITA_IT=1.
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaDetailsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-details-"))
        cls.result = run_krita_module("details", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_each_face_and_hand_is_repainted_on_its_own_layer(self):
        self.assertEqual(self.r["layers"], ["Enhanced face", "Enhanced hand"])
        self.assertEqual(self.r["counts"], {"face": 1, "hand": 1, "foot": 0})
        self.assertEqual(self.r["top"][-2:], ["Enhanced face", "Enhanced hand"])
        self.assertTrue(self.r["unchanged"])  # the original layers are never changed

    def test_all_parts_are_found_in_one_detection_graph(self):
        self.assertEqual(self.r["detection_runs"], [["face", "hand", "foot"]])

    def test_each_part_uses_its_prompt_at_the_chosen_strength(self):
        self.assertEqual(self.r["denoise"], [0.45, 0.45])
        self.assertIn("eyes", self.r["prompts"][0])
        self.assertIn("five fingers", self.r["prompts"][1])
        self.assertEqual(self.r["recipe"], {"kinds": ["face", "hand", "foot"], "strength": 0.45})
        self.assertEqual(self.r["items"], [["face", [20, 8, 30, 30]], ["hand", [12, 50, 25, 25]]])

    def test_each_part_is_enlarged_with_the_upscale_model_not_blurred(self):
        # a plain enlargement left faces softer than before at a low strength
        self.assertEqual(self.r["sharpened"], [True, True])
        self.assertEqual(self.r["work_scale"], [1024, 1024])

    def test_marked_areas_are_repainted_one_by_one_with_the_chosen_kind(self):
        m = self.r["marked"]
        self.assertEqual(m["layers"], ["Enhanced hand", "Enhanced hand"])
        self.assertEqual(m["counts"], {"hand": 2})
        self.assertTrue(all("five fingers" in p for p in m["prompts"]))
        self.assertEqual(m["detected"], [])  # no detection: the user said where
        self.assertEqual(m["regions"], [[10, 10, 30, 30], [80, 40, 30, 30]])
        self.assertEqual(m["mode"], "marked")
        self.assertTrue(m["mark_gone"])  # the details mark did its job
        self.assertTrue(m["other_kept"])

    def test_a_tiny_detection_is_skipped(self):
        self.assertNotIn(["face", [100, 5, 8, 8]], self.r["items"])

    def test_the_users_marks_are_left_as_they_were(self):
        self.assertTrue(self.r["mark_kept"])
        self.assertTrue(self.r["mark_visible"])

    def test_nothing_found_adds_nothing_and_a_bad_strength_is_refused(self):
        self.assertEqual(self.r["none"], [[], {"foot": 0}])
        self.assertIn("detail strength", self.r["bad_strength"])


if __name__ == "__main__":
    unittest.main()
