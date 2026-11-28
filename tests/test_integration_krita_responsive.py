"""Krita keeps answering during long jobs, inside the real Krita. Skipped unless
ATELIER_KRITA_IT=1. Measured on 4225 and 4310 px photos: Portrait's Apply held the window 9.2 s,
Landscape's Analyze 4.9 s; past about 5 s the desktop says Krita is not responding."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaResponsiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-responsive-"))
        cls.result = run_krita_module("responsive", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_pure_work_runs_on_the_jobs_worker_thread(self):
        self.assertTrue(self.r["offload_thread"])
        self.assertEqual(self.r["offload_args"], 5)
        self.assertEqual(self.r["offload_error"], "bad pixels")  # raised back on the GUI thread
        self.assertTrue(self.r["off_gui_threaded"])
        self.assertTrue(self.r["off_gui_plain"])  # an engine without a worker: done in place
        self.assertEqual(self.r["offload_cancelled"], "job cancelled")

    def test_the_panels_engine_lists_the_installed_models(self):
        # without these the panel's operations saw no model: Upscale never used RealPLKSR or
        # 1xDeJPG, Remove with Klein never used the object-remove LoRA
        self.assertEqual(self.r["listings"]["upscalers"], ["4xNomosWebPhoto_RealPLKSR.safetensors"])
        self.assertEqual(self.r["listings"]["loras"], ["flux-2-klein-4B-object-remove.safetensors"])

    def test_work_on_the_gui_thread_lets_krita_breathe_at_a_pace(self):
        self.assertEqual(self.r["breathe_handles"], 1)
        self.assertEqual(self.r["breathe_paced"], 1)
        self.assertEqual(self.r["breathe_later"], 2)


if __name__ == "__main__":
    unittest.main()
