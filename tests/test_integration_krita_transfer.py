"""Object Transfer inside the real Krita (fake engine): an object cut from a reference document
lands in the picture on its own layer, ready for Krita's transform tool and for Integrate.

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
class KritaTransferTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-transfer-"))
        cls.result = run_krita_module("transfer", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result.get("ok"), self.result.get("error"))
        self.r = self.result

    def test_the_object_lands_on_its_own_layer_low_in_the_middle(self):
        p = self.r["plain"]
        self.assertEqual(p["tree"], [["Picture", []],
                                     ["Transferred object", ["Transferred object area"]]])
        # 80 x 70 fits 40 % of 200 px (80) and is never enlarged: its own size, standing at 180
        self.assertEqual(p["bounds"], [110, 110, 80, 70])
        self.assertEqual(p["inside"], self.r["white"] + [255])
        self.assertEqual(p["outside"], [30, 120, 60, 255])
        # the active layer, ready for Ctrl+T and Integrate (headless Krita has no view to show it)
        self.assertIn(p["active"], ("Transferred object", None))
        self.assertEqual(p["operation"], "transfer_object")
        self.assertEqual(p["params"]["taken"], [60, 30, 80, 70])
        self.assertEqual(p["params"]["placed"], [110, 110, 80, 70])
        self.assertEqual(p["model"], "")

    def test_the_reference_and_the_picture_are_never_changed(self):
        self.assertTrue(self.r["plain"]["source_kept"])
        self.assertTrue(self.r["plain"]["target_kept"])

    def test_integrate_takes_the_transferred_layer(self):
        self.assertEqual(self.r["integrate_mark"], "Atelier mark: integrate")

    def test_inside_the_pictures_box_it_fits_standing_on_its_bottom(self):
        # 80 x 70 into 100 x 60: 69 x 60, centred, on the box's bottom (y 20 + 60 - 60)
        self.assertEqual(self.r["box"]["placed"], [25, 20, 69, 60])
        self.assertEqual(self.r["box"]["inside"], self.r["white"] + [255])

    def test_without_an_object_it_says_so(self):
        self.assertEqual(self.r["no_object"],
                         "NoObject: there is no object: select it or find it in the reference first")

    def test_birefnet_can_refine_the_object_first(self):
        r = self.r["refined"]
        self.assertEqual((r["model"], r["refine"]), ("BiRefNet HR-matting", True))
        self.assertEqual(r["taken"], [60, 31, 80, 69])  # the mask started at row 32: one row joined


if __name__ == "__main__":
    unittest.main()
