"""Selective colour (black and white, sepia, per-object colour) inside the real Krita, checked on
the rendered projection, not only on the layer properties.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


def is_gray(rgb, tolerance=3):
    return max(rgb) - min(rgb) <= tolerance


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaColourTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-colour-"))
        cls.result = run_krita_module("colour", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_full_colour_adds_no_layers(self):
        self.assertEqual(self.r["full"]["layers"], [])
        self.assertEqual(self.r["full"]["top_level"], ["Background"])

    def test_black_and_white_renders_gray_and_keeps_user_layers(self):
        bw = self.r["bw"]
        self.assertFalse(is_gray(self.r["base_pixel"]))  # the background is warm
        self.assertTrue(is_gray(bw["rendered"]), bw["rendered"])
        self.assertEqual(bw["top_level"], ["Background", "Atelier desaturate"])
        gray = bw["described"]["gray"]
        self.assertEqual((gray["blend"], gray["opacity"]), ("saturation", 255))
        self.assertEqual(gray["pixel"][:3], [128, 128, 128])
        self.assertIsNone(gray["mask"])  # the whole image
        self.assertTrue(bw["unchanged"])  # user layers untouched

    def test_sepia_renders_warm_and_replaces_the_previous_layers(self):
        sepia = self.r["sepia"]
        rendered = sepia["rendered"]
        self.assertFalse(is_gray(rendered), rendered)
        self.assertGreater(rendered[0] - rendered[2], 20, rendered)  # warm, red over blue
        self.assertEqual([child for child in sepia["described"]], ["gray", "tint"])
        self.assertEqual(sepia["described"]["tint"]["blend"], "color")
        self.assertEqual(sepia["described"]["tint"]["opacity"], 166)
        self.assertEqual(sepia["desaturates"], 1)
        self.assertEqual(sepia["tints"], 1)

    def test_per_object_keeps_the_chosen_object_in_colour(self):
        r = self.r["per_object"]
        self.assertTrue(is_gray(r["outside"]), r["outside"])
        self.assertFalse(is_gray(r["inside"]), r["inside"])
        self.assertEqual(r["gray"]["mask"], {"inside": 0, "outside": 255})
        only = self.r["per_object_only"]
        self.assertTrue(is_gray(only["inside"]), only["inside"])
        self.assertFalse(is_gray(only["outside"]), only["outside"])
        self.assertEqual(only["gray"]["mask"], {"inside": 255, "outside": 0})

    def test_bad_inputs(self):
        self.assertIn("masks", self.r["errors"]["no_masks"])
        self.assertIn("unknown colour mode", self.r["errors"]["bad_mode"])

    def test_clear_removes_only_our_layers(self):
        self.assertEqual(self.r["cleared"], [True, False])
        self.assertEqual(self.r["top_level_after"], ["Background"])


if __name__ == "__main__":
    unittest.main()
