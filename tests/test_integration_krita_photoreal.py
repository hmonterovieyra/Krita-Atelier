"""Back to photo inside the real Krita, with a stand-in ComfyUI and a stand-in Klein.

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
class KritaPhotorealTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-photoreal-"))
        cls.result = run_krita_module("photoreal", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))

    def test_sdxl_repaints_the_canvas_as_a_photo_only_in_the_zone(self):
        s = self.result["sdxl"]
        self.assertEqual((s["layer"], s["operation"]), ("Back to photo", "back_to_photo"))
        self.assertEqual(s["layers"]["Back to photo"]["masks"], ["Back to photo area"])
        self.assertEqual(s["inside"], [30, 200, 40])  # the zone: the repaint
        self.assertEqual(s["outside"], [200, 60, 60])  # outside: the picture as it was
        self.assertEqual(s["denoise"], [0.4])  # strength 0.5 (plan.photo_denoise)
        self.assertTrue(s["controlnet"])  # fidelity keeps the canvas edges
        self.assertTrue(any(t.startswith("a red wall, RAW photograph") for t in s["texts"]), s)
        self.assertTrue(any("painting, drawing" in t for t in s["texts"]), s)
        self.assertEqual(s["recipe"], {"strength": 0.5, "denoise": 0.4, "fidelity": 0.6,
                                       "zone": True})
        self.assertEqual(s["stages"], ["generate", "layers", "upload"])

    def test_klein_edits_into_a_photo_at_the_strength(self):
        # the strength goes to Klein's edit (keep LoRA or the layer's opacity, klein_edit.edit)
        k = self.result["klein"]
        self.assertEqual(k["layer"], "Back to photo")
        self.assertEqual(k["layers"]["Back to photo"], {"opacity": 255, "masks": []})
        self.assertTrue(k["call"]["instruction"].startswith("Turn image 1 into a real photograph"))
        self.assertEqual(k["call"]["common"], ["seed", "strength"])
        self.assertEqual(k["call"]["strength"], 0.8)

    def test_a_zone_of_another_size_is_refused(self):
        self.assertIn("120x80", self.result["bad_zone"])
