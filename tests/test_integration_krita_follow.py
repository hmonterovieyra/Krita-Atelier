"""Follow the photo inside the real Krita: BiRefNet's matte (a fake engine) moves a mask's edge to
the photo's.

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
class KritaFollowPhotoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-follow-"))
        cls.result = run_krita_module("follow_photo", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result.get("ok"), self.result.get("error"))
        self.r = self.result

    def test_the_edge_moves_to_the_photo_and_the_rest_stays(self):
        # the object starts at row 590 in the photo, the mask at 600: 595 joins the mask, 580
        # (above the object) stays out, 650 (inside) stays in, and so does the far outside
        self.assertEqual(self.r["column"], {"580": 0, "595": 255, "650": 255})
        self.assertEqual(self.r["outside"], 0)
        self.assertTrue(self.r["returned_is_stored"])
        self.assertEqual(self.r["colour"], [0, 0, 255])  # still red (Krita's bytes are BGRA)

    def test_birefnet_sees_the_photo_not_the_mask_shown_over_it(self):
        # the mask layer is shown in red while refining: BiRefNet traced that red shape instead
        # of the man on a real photo (2026-11-28)
        self.assertFalse(self.r["red_seen"])
        self.assertTrue(self.r["mask_visible_after"])  # shown again afterwards

    def test_birefnet_sees_only_the_crop_around_the_mask(self):
        self.assertEqual(self.r["graphs"], [["AtelierBiRefNet", "LoadImage", "MaskToImage",
                                             "SaveImage"]])
        [(width, height)] = self.r["uploads"]
        # the mask's box (600 x 400) grown by 15 % on each side, kept inside the photo
        self.assertEqual((width, height), (780, 460))

    def test_without_the_node_it_says_how_to_install_it_and_uploads_nothing(self):
        self.assertEqual(self.r["missing"],
                         "ValueError: BiRefNet is not installed in ComfyUI: see "
                         "comfyui_nodes/atelier_birefnet")
        self.assertEqual(self.r["missing_uploads"], 0)

    def test_an_empty_mask_has_nothing_to_follow(self):
        self.assertEqual(self.r["empty"], "ValueError: the mask is empty: nothing to follow")
