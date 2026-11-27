"""Smooth artifacts inside the real Krita: lines on a smooth sky are found (not the texture
below it) and filled from around, on a "Smoothed" layer.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaSmoothTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-smooth-"))
        cls.result = run_krita_module("smooth", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_find_marks_the_lines_on_the_sky_and_not_the_texture(self):
        self.assertEqual(self.r["marks"], {"line": True, "line2": True, "sky": False,
                                           "texture": 0})
        self.assertGreater(self.r["share"], 0)

    def test_find_stays_inside_the_selection(self):
        self.assertEqual(self.r["half_marks"], {"left_line": True, "right_line": False})
        self.assertLess(self.r["half_share"], self.r["share"])

    def test_smooth_fills_the_lines_with_the_sky_on_its_own_layer(self):
        self.assertEqual(self.r["layers"], ["Photo", "Smoothed"])
        self.assertEqual(self.r["layer_mask"], ["Smoothed area"])
        for key in ("line", "line2"):
            for got, want in zip(self.r["after"][key], self.r["expected"][key]):
                self.assertLessEqual(abs(got - want), 8, (key, self.r["after"], self.r["expected"]))
        self.assertEqual(self.r["after"]["texture"], self.r["texture_before"])
        self.assertFalse(self.r["mark_left"])

    def test_recipe_and_missing_area(self):
        recipe = self.r["recipe"]
        self.assertEqual((recipe["operation"], recipe["model"]), ("smooth", "krita"))
        self.assertEqual((recipe["params"]["grow"], recipe["params"]["feather"]), (3, 2))
        self.assertIn("mark or a selection", self.r["no_area"])


if __name__ == "__main__":
    unittest.main()
