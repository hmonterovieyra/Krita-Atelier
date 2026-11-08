"""SAM 3.1 segmentation inside the real Krita with a fake engine (mask PNGs), and the Krita
selection/box conversions built on it.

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
class KritaSegmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-segment-"))
        cls.result = run_krita_module("segment", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_text_prompt_returns_one_object_per_mask(self):
        f = self.r["find"]
        self.assertEqual(f["count"], 2)
        self.assertEqual(f["bboxes"], [[10, 10, 20, 10], [60, 40, 10, 10]])
        self.assertEqual(f["names"], ["cat", "cat"])
        self.assertEqual(f["checkpoint"], "sam3.1_multiplex_fp16.safetensors")
        d = f["detect"]
        self.assertEqual((d["threshold"], d["refine_iterations"], d["individual_masks"]),
                         (0.35, 2, True))

    def test_masks_become_krita_selections(self):
        s = self.r["selection"]
        self.assertEqual(s["inside"], 255)
        self.assertEqual(s["outside"], 0)
        self.assertEqual(s["bounds"], [10, 10, 20, 10])

    def test_box_mode_segments_inside_the_rectangle(self):
        b = self.r["box"]
        self.assertEqual(b["bbox"], [60, 40, 10, 10])
        self.assertEqual(b["detect"]["bboxes"], [{"x": 55, "y": 35, "width": 20, "height": 20}])
        self.assertFalse(b["detect"]["individual_masks"])

    def test_analysis_boxes_become_pixels(self):
        self.assertEqual(self.r["normalized"], [60, 40, 30, 20])

    def test_empty_masks_and_bad_inputs(self):
        self.assertEqual(self.r["empty"], 0)
        self.assertIn("description", self.r["errors"]["no_text"])
        self.assertIn("box", self.r["errors"]["bad_box"])

    def test_reports_upload_segment_and_masks_stages(self):
        self.assertEqual(self.r["stages"], [["upload", 0, 3], ["segment", 1, 3], ["masks", 2, 3]])


if __name__ == "__main__":
    unittest.main()
