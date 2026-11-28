"""Sharpen inside the real Krita. Skipped unless ATELIER_KRITA_IT=1."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaSharpenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-sharpen-"))
        cls.result = run_krita_module("sharpen", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_each_method_sharpens_the_edge_and_leaves_the_flat_areas(self):
        for method, blend, kind in (("high_pass", "overlay", "paintlayer"),
                                    ("unsharp", "copy", "filterlayer"),
                                    ("edges", "copy", "filterlayer")):
            m = self.r[method]
            (flat_dark, dark_edge, light_edge, flat_light) = m["after"]
            b = m["before"]
            self.assertLess(dark_edge, b[1], method)  # the dark side of the edge darker
            self.assertGreater(light_edge, b[2], method)  # the light side lighter
            self.assertLessEqual(abs(flat_dark - b[0]), 2, method)  # far from the edge: as it was
            self.assertLessEqual(abs(flat_light - b[3]), 2, method)
            self.assertEqual((m["blend"], m["type"]), (blend, kind), method)
            self.assertEqual(m["top"], ["Photo", "Atelier sharpen"], method)
            self.assertTrue(m["same_layer"], method)  # the amount alone: live, no rebuild
            self.assertEqual(m["removed"], [True, False, ["Photo"]], method)
        self.assertEqual(self.r["high_pass"]["opacity_after"], 102)  # 40 %

    def test_frequency_separation_rebuilds_the_picture(self):
        s = self.r["separate"]
        self.assertEqual(s["name"], "Frequency separation")
        self.assertEqual(s["children"], ["Low frequency", "High frequency"])
        self.assertEqual(s["blends"], ["normal", "grain_merge"])
        for a, b in zip(s["after"], s["before"]):
            self.assertLessEqual(abs(a - b), 3, s)  # low + high = the picture
        low_dark, low_light = s["low_edge"]
        self.assertGreater(low_dark, 60)  # the low frequency is the blurred picture
        self.assertLess(low_light, 180)


if __name__ == "__main__":
    unittest.main()
