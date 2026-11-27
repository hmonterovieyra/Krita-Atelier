""""Save everything" inside the real Krita: one PNG per generated layer and the final image.

Skipped unless ATELIER_KRITA_IT=1.
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-export-"))
        cls.result = run_krita_module("export", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_the_names_match_the_layers_the_operations_create(self):
        self.assertEqual(self.r["layer_names"], {"missing": [], "extra": []})
        self.assertTrue(self.r["prefix"])

    def test_the_newer_operations_and_the_layers_inside_groups_are_saved(self):
        self.assertEqual(self.r["newer"], [
            "calle_01_cleaned.png", "calle_02_smoothed.png", "calle_03_integrated-object.png",
            "calle_04_foto-bar_edited.png", "calle_05_ai-refine.png", "calle_06_claude-monet.png",
            "calle_final_claude-monet.png"])  # named after the visible techniques, as before

    def test_every_generated_layer_and_the_final_image_are_saved_with_automatic_names(self):
        # hidden alternatives are saved too; the user's own layer and the mark are not
        self.assertEqual(self.r["files"], [
            "mi-perro_01_generated.png", "mi-perro_02_andy-warhol.png",
            "mi-perro_03_vincent-van-gogh-saint-remy-period.png", "mi-perro_final_andy-warhol.png"])
        self.assertEqual(self.r["layer_png"], [80, 60, 200])

    def test_the_final_image_is_what_the_canvas_shows_without_the_marks(self):
        red, green, blue = self.r["final_pixel"]
        self.assertGreater(green, 150)  # the visible Warhol layer, not the magenta mark
        self.assertLess(red, 60)
        self.assertTrue(self.r["mark_visible_after"])

    def test_saving_again_never_overwrites(self):
        self.assertEqual(self.r["again"], ["mi-perro_01_generated-2.png"])
        self.assertEqual(self.r["without_final"], 3)

    def test_a_document_without_generated_layers_saves_only_the_final_image(self):
        self.assertEqual(self.r["nothing"], ["empty_final.png"])


if __name__ == "__main__":
    unittest.main()
