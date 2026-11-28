"""Reduce noise inside the real Krita. Skipped unless ATELIER_KRITA_IT=1."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaDenoiseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-denoise-"))
        cls.result = run_krita_module("denoise", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_wavelet_reduces_the_noise_live(self):
        w = self.r["wavelet"]
        self.assertEqual((w["shown"], w["type"]), (["Noise reduction"], "filterlayer"))
        self.assertLess(w["spread"], self.r["noisy"] * 0.7)  # visibly less noise
        self.assertGreater(w["weaker"], w["spread"])  # less strength, less smoothing
        self.assertTrue(w["same_layer"])  # live: the filter changes, nothing rebuilt
        self.assertTrue(self.r["ai_first"].startswith("ValueError"), self.r["ai_first"])
        self.assertEqual(self.r["removed"], [True, False, ["Photo"]])

    def test_the_ai_model_cleans_a_copy_dosed_by_its_opacity(self):
        self.assertTrue(self.r["missing"].startswith("ModelMissing"), self.r["missing"])
        a = self.r["ai"]
        self.assertEqual((a["shown"], a["type"]), (["Denoised (AI)"], "paintlayer"))
        self.assertEqual(a["model"], "1xDeNoise_realplksr_otf.safetensors")
        self.assertIn("ImageUpscaleWithModel", a["graph"])
        self.assertEqual((a["opacity"], a["opacity_after"]), (153, 51))  # 60 %, then 20 %


if __name__ == "__main__":
    unittest.main()
