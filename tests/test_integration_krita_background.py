"""Background Studio inside the real Krita (fake engine): remove the background, put a new one
behind the subject, and refine the subject's edge with BiRefNet; the photo is never changed.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"
GENERATED = [30, 90, 200, 255]  # the fake engine's generated picture
FILLED = [200, 40, 40, 255]  # the fake engine's inpaint at denoise 1.0
WHITE = [240, 240, 240, 255]


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaBackgroundTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-background-"))
        cls.result = run_krita_module("background", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result.get("ok"), self.result.get("error"))
        self.r = self.result

    def test_remove_keeps_the_subject_over_transparency_and_never_changes_the_photo(self):
        r = self.r["remove"]
        self.assertEqual([tuple(n) for n in r["tree"]], [("Photo", "paintlayer", []),
                                     ("Subject", "paintlayer", ["Subject area"])])
        self.assertTrue(r["photo_kept"])
        self.assertFalse(r["photo_visible"])  # hidden, not changed
        self.assertEqual(r["hidden"], ["Photo"])
        self.assertEqual(r["subject"], WHITE)
        self.assertEqual(r["outside"][3], 0)
        self.assertEqual((r["operation"], r["layer"]), ("remove_background", "Subject"))
        self.assertEqual(r["model"], "")  # no model ran

    def test_without_a_subject_it_says_so(self):
        self.assertEqual(self.r["no_subject"],
                         "NoSubject: there is no subject: find it or select it first")

    def test_a_colour_behind_the_subject_with_its_light_and_shadow(self):
        r = self.r["colour"]
        self.assertEqual([tuple(n) for n in r["tree"]], [("Photo", "paintlayer", []),
                                     ("New background", "paintlayer", []),
                                     ("Contact shadow", "paintlayer", []),
                                     ("Subject", "paintlayer", ["Subject area"]),
                                     ("Subject light", "paintlayer", ["Subject light area"])])
        self.assertTrue(r["photo_kept"])
        self.assertEqual(r["far"], [0, 0, 255, 255])
        self.assertEqual(r["new_background"], [0, 0, 255, 255])
        red, green, blue, _ = r["subject"]
        self.assertGreater(blue, red)  # the white subject took the blue around it
        self.assertLess(red, 240)
        self.assertEqual(r["graphs"], 0)  # nothing sent to ComfyUI
        self.assertEqual(r["operation"], "change_background")
        self.assertEqual((r["params"]["source"], r["params"]["light"], r["params"]["shadow"]),
                         ("colour", 0.5, True))

    def test_light_and_shadow_can_be_left_out(self):
        self.assertEqual([tuple(n) for n in self.r["plain"]["tree"]], [("Photo", "paintlayer", []),
                                                   ("New background", "paintlayer", []),
                                                   ("Subject", "paintlayer", ["Subject area"])])
        self.assertEqual(self.r["plain"]["subject"], WHITE)

    def test_a_gradient_from_top_to_bottom(self):
        self.assertEqual(self.r["gradient"], {"top": [255, 0, 0, 255], "bottom": [0, 0, 255, 255]})

    def test_the_users_photo_covers_the_picture(self):
        self.assertEqual(self.r["image"]["far"], [250, 200, 10, 255])
        self.assertEqual(self.r["image"]["corner"], [250, 200, 10, 255])
        self.assertTrue(self.r["bad_image"].startswith("ValueError: cannot read the background photo"))

    def test_klein_generates_it_and_the_subject_stays_on_top(self):
        r = self.r["klein"]
        self.assertIn("EmptyFlux2LatentImage", r["types"])
        self.assertTrue(any("Replace the background behind the main subject of image 1 with a "
                            "quiet beach" in p for p in r["prompts"]))
        self.assertEqual(r["far"], GENERATED)
        self.assertEqual(r["subject"], WHITE)
        self.assertEqual(r["model"], "flux-2-klein-4b-Q4_K_M.gguf")

    def test_sdxl_fills_everything_but_the_subject(self):
        r = self.r["sdxl"]
        self.assertEqual(r["denoises"], [1.0])
        self.assertTrue(any("a quiet beach" in p for p in r["prompts"]))
        self.assertEqual(r["far"], FILLED)
        self.assertEqual(r["subject"], WHITE)
        self.assertTrue(r["photo_kept"])
        self.assertEqual([name for name, _, _ in r["tree"]],
                         ["Photo", "New background", "Subject"])

    def test_birefnet_moves_the_edge_to_the_photo(self):
        self.assertEqual(self.r["refine"], {"joined": 255, "above": 0, "inside": 255, "far": 0})
        self.assertEqual(self.r["no_birefnet"],
                         "ValueError: BiRefNet is not installed in ComfyUI: see "
                         "comfyui_nodes/atelier_birefnet")


if __name__ == "__main__":
    unittest.main()
