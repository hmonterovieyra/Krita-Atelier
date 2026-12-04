"""Finishing (tone, focus, depth of field, vignette, grain) inside the real Krita, checked on the
rendered projection and on the masks that limit each effect.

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
class KritaFinishingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-finishing-"))
        cls.result = run_krita_module("finishing", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_tone_lifts_the_shadows_and_keeps_user_layers(self):
        t = self.r["tone"]
        self.assertEqual([name for name in t["layers"]], ["Atelier tone"])
        tone = t["layers"]["Atelier tone"]
        self.assertEqual((tone["type"], tone["blend"], tone["opacity"]), ("paintlayer", "normal", 255))
        self.assertIsNone(tone["mask"])
        self.assertGreater(sum(t["after"]), sum(t["before"]), t)
        self.assertTrue(t["unchanged"])

    def test_vignette_darkens_the_corners_only(self):
        v = self.r["vignette"]
        vignette = v["layers"]["Atelier vignette"]
        self.assertEqual((vignette["type"], vignette["blend"], vignette["opacity"]),
                         ("paintlayer", "multiply", 120))
        self.assertEqual(vignette["mask"]["corner"], 255)
        self.assertEqual(vignette["mask"]["center"], 0)
        self.assertLess(sum(v["corner"]), sum(v["corner_before"]))
        self.assertEqual(v["center"], [200, 180, 150])  # the middle keeps the original tone

    def test_grain_adds_noise_over_the_image(self):
        g = self.r["grain"]
        grain = g["layers"]["Atelier grain"]
        self.assertEqual((grain["type"], grain["blend"], grain["opacity"]), ("paintlayer", "overlay", 90))
        base = g["before"]
        differences = [max(abs(a - b) for a, b in zip(sample, base)) for _, sample in g["samples"]]
        self.assertGreaterEqual(max(differences), 2, g["samples"])

    def test_strength_scales_each_effect(self):
        s = self.r["strength"]
        self.assertEqual(s["layers"]["Atelier vignette"]["opacity"], 240)  # 120 at 100 %
        self.assertEqual(s["layers"]["Atelier grain"]["opacity"], 45)  # 90 at 100 %
        self.assertEqual(s["layers"]["Atelier tone"]["opacity"], 255)  # the filter itself, stronger
        self.assertGreater(sum(s["tone_after"]), sum(s["tone_at_100"]), s)

    def test_focus_sharpens_the_subject_and_more_strength_sharpens_more(self):
        # Krita's own Unsharp filter, run from a script, ignored its amount and blurred
        s = self.r["sharpness"]
        self.assertGreater(s["focus_100"]["inside"], s["before"]["inside"], s)
        self.assertGreater(s["focus_200"]["inside"], s["focus_100"]["inside"], s)
        self.assertEqual(s["focus_100"]["outside"], s["before"]["outside"], s)  # only the subject
        self.assertEqual(s["layers"], ["Atelier focus"])  # no working layer left behind

    def test_focus_and_depth_of_field_need_the_subject_mask(self):
        self.assertIn("subject mask", self.r["errors"]["focus_without_mask"])
        self.assertIn("subject mask", self.r["errors"]["dof_without_mask"])
        self.assertIn("120x80", self.r["errors"]["bad_mask"])

    def test_focus_keeps_the_subject_sharp_and_blurs_the_background(self):
        before, after = self.r["checker_before"], self.r["checker"]
        self.assertEqual(before["left"], [255, 255, 255])
        self.assertEqual(before["right"], [255, 255, 255])
        self.assertEqual(after["left"], before["left"])  # inside the subject mask: unchanged
        self.assertLess(sum(after["right"]), sum(before["right"]))  # blurred behind the subject
        focus = after["layers"]["Atelier focus"]
        dof = after["layers"]["Atelier depth of field"]
        self.assertEqual((focus["mask"]["left"], focus["mask"]["right"]), (255, 0))
        self.assertEqual((dof["mask"]["left"], dof["mask"]["right"]), (0, 255))

    def test_depth_of_field_blurs_by_the_depth_from_da3(self):
        d = self.r["depth"]
        # sharp on the subject, full blur far away and in the sky (DA3 put it near), a little
        # blur near the subject's depth: (200 - 190) * 255 // 96
        self.assertEqual((d["subject"], d["far"], d["near"], d["sky"]), (0, 255, 26, 255))
        self.assertEqual(d["mask"], [0, 255, 26])  # the depth of field layer uses it
        self.assertEqual(d["uploads"], 1)
        self.assertEqual(d["graphs"], [["CLIPTextEncode", "CheckpointLoaderSimple", "DA3Inference",
                                        "DA3Render", "LoadDA3Model", "LoadImage", "MaskToImage",
                                        "SAM3_Detect", "SaveImage"]])
        self.assertIn("120x80", d["bad_mask"])

    def test_each_effect_is_a_stage_of_the_job(self):
        # the progress bar and its label say which effect is being made, in the order applied
        self.assertEqual(self.r["stages"], [["tone", 0, 5], ["focus", 1, 5],
                                            ["depth_of_field", 2, 5], ["vignette", 3, 5],
                                            ["grain", 4, 5]])

    def test_layers_stack_in_a_fixed_order(self):
        self.assertEqual(self.r["checker"]["order"],
                         ["Background", "Atelier focus", "Atelier depth of field"])
        self.assertEqual(self.r["all"]["order"],
                         ["Background", "Atelier tone", "Atelier focus", "Atelier depth of field",
                          "Atelier vignette", "Atelier grain"])
        self.assertEqual(self.r["all"]["count"], 5)

    def test_clear_removes_only_our_layers(self):
        self.assertEqual(self.r["cleared"], [True, False])
        self.assertEqual(self.r["top_level_after"], ["Background"])


if __name__ == "__main__":
    unittest.main()
