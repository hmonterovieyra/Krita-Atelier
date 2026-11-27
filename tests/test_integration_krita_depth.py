"""Marks and result layers in 16 and 32-bit documents inside the real Krita: the plugin writes
8-bit pixels, which a 16-bit document (a camera NEF) showed as nothing at all.

Skipped unless ATELIER_KRITA_IT=1.
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


def near(rgb, expected, tolerance=6):
    return all(abs(a - b) <= tolerance for a, b in zip(rgb, expected))


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaColourDepthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-depth-"))
        cls.result = run_krita_module("depth", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))

    def test_marks_show_their_colour_at_every_depth(self):
        for depth in ("U8", "U16", "F32"):
            m = self.result[depth]["mark"]
            self.assertFalse(near(m["inside"], [255, 255, 255]), (depth, m))  # red at half opacity
            # clearly red; paler at 16 and 32 bits (243, 188, 188 against 242, 142, 142 at 8),
            # where Krita blends the half-opaque mark differently
            self.assertGreater(m["inside"][0], m["inside"][1] + 40, (depth, m))
            self.assertTrue(near(m["outside"], [255, 255, 255]), (depth, m))
            self.assertEqual(m["bbox"], [30, 20, 40, 40], depth)

    def test_result_layers_show_their_pixels_at_every_depth(self):
        for depth in ("U8", "U16", "F32"):
            self.assertTrue(near(self.result[depth]["layer"], [200, 30, 30]),
                            (depth, self.result[depth]["layer"]))

    def test_refine_layers_stay_inside_their_mask_at_every_depth(self):
        for depth in ("U8", "U16", "F32"):
            r = self.result[depth]["refine"]
            self.assertTrue(near(r["inside"], [30, 60, 200]), (depth, r))
            self.assertTrue(near(r["outside"], [255, 255, 255]), (depth, r))


if __name__ == "__main__":
    unittest.main()
