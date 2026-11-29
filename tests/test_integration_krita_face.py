"""Face crops for the plus-face IP-Adapter inside the real Krita environment (QImage only).

Skipped unless ATELIER_KRITA_IT=1 (needs PyQt5 from Krita; no display strictly needed but the
harness uses Krita's Python).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"
FACE_RED = [220, 40, 30]


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against Krita's Python")
class KritaFaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-face-"))
        cls.result = run_krita_module("face", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_crop_is_a_square_face_centered_image(self):
        c = self.r["crop"]
        self.assertEqual(c["size"], [512, 512])
        self.assertEqual(c["center"], FACE_RED)  # the face stays in the middle
        self.assertNotEqual(c["corner"], FACE_RED)  # the margin brings some background

    def test_boxes_larger_than_the_image_are_clamped(self):
        self.assertEqual(self.r["huge"]["size"], [512, 512])

    def test_the_center_fallback_works_without_a_box(self):
        self.assertEqual(self.r["center"]["size"], [512, 512])
        self.assertEqual(self.r["analysis_center"], 512)

    def test_an_analysis_face_becomes_the_crop(self):
        self.assertEqual(self.r["analysis"]["size"], [512, 512])
        self.assertEqual(self.r["analysis"]["center"], FACE_RED)

    def test_bad_inputs(self):
        errors = self.r["errors"]
        self.assertIn("face box", errors["bad_box"])
        self.assertIn("positive size", errors["empty_box"])
        self.assertIn("could not read", errors["missing_file"])
        self.assertIn("no face", errors["no_face"])

    def test_generate_uses_the_plus_face_adapter_and_records_it(self):
        g = self.r["generate"]
        self.assertEqual(g["adapters"], ["ip-adapter_sdxl_vit-h.safetensors",
                                         "ip-adapter-plus-face_sdxl_vit-h.safetensors"])
        self.assertTrue(g["face_uploads"])
        self.assertEqual((g["recipe_references"][1]["face"], g["recipe_references"][1]["weight"]),
                         (True, 0.8))
        self.assertEqual(self.r["recipe"][1]["face"], True)


if __name__ == "__main__":
    unittest.main()
