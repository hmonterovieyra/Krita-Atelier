"""Light Lab inside the real Krita (fake engine): light layers in a group over the untouched
photo, limited to a region, and the AI relight with the photo's detail kept.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"
KLEIN = "flux-2-klein-4b-Q4_K_M.gguf"
GREY = [100, 100, 100]


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaLightLabTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-light-"))
        cls.result = run_krita_module("light_lab", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result.get("ok"), self.result.get("error"))
        self.r = self.result

    def test_each_light_is_a_layer_in_a_group_over_the_photo(self):
        lay = self.r["layers"]
        self.assertEqual(lay["tree"], [["Photo", []],
                                       ["Atelier light", ["Shadows", "Key light",
                                                          "Fill light"]]])
        self.assertEqual(lay["blends"], {"Shadows": "multiply",
                                         "Key light": "dodge", "Fill light": "dodge"})
        self.assertEqual((lay["operation"], lay["model"], lay["lights"], lay["region"]),
                         ("light_layers", "", 2, "whole"))
        self.assertTrue(lay["kept"])

    def test_the_key_lights_side_is_brighter(self):
        lay = self.r["layers"]
        self.assertGreater(sum(lay["left"]), sum(lay["right"]))  # loop: key from the upper left

    def test_a_region_limits_the_light(self):
        s = self.r["subject_only"]
        self.assertEqual(s["tree"][1], ["Atelier light", ["Shadows", "Key light",
                                                          "Light area"]])
        self.assertEqual(s["outside"], GREY)
        self.assertGreater(s["inside"][0], s["inside"][2])  # the red gel on the white subject

    def test_wrong_inputs_say_so(self):
        self.assertEqual(self.r["bad_depth"],
                         "ValueError: depth must have w * h = 24000 values, got 10")
        self.assertEqual(self.r["no_mask"],
                         "ValueError: the subject region needs its mask")

    def test_relight_takes_klein_s_light_and_the_photo_s_detail(self):
        r = self.r["relight"]
        self.assertEqual(r["tree"], [["Photo", []],
                                     ["Atelier relight", ["Relit light", "Original detail"]]])
        self.assertEqual(r["blends"], {"Relit light": "normal", "Original detail": "grain_merge"})
        # a flat area: Klein's colour, the photo adds no detail there (grain merge of a flat grey)
        for got, want in zip(r["flat"], self.r["generated"]):
            self.assertLessEqual(abs(got - want), 3, r["flat"])
        self.assertEqual((r["operation"], r["model"], r["edits"]), ("relight", KLEIN, 1))
        self.assertTrue(r["instruction"].startswith("Relight image 1 with a "))
        self.assertIn("warm haze", r["instruction"])
        self.assertGreaterEqual(r["radius"], 2)
        self.assertEqual(r["transfer"], "gaussian")  # no light transfer node: Krita's blur
        self.assertTrue(r["kept"])

    def test_relight_splits_light_and_detail_along_the_photo_s_edges_with_the_node(self):
        r = self.r["relight_guided"]
        self.assertEqual(r["tree"], [["Photo", []],
                                     ["Atelier relight", ["Relit light", "Original detail"]]])
        self.assertEqual(r["blends"], {"Relit light": "normal", "Original detail": "grain_merge"})
        # the node's light as it is (no blur on top) and its detail (flat grey here) adds nothing
        for got, want in zip(r["flat"], r["light"]):
            self.assertLessEqual(abs(got - want), 1, r["flat"])
        self.assertEqual(r["transfer"], "guided")
        self.assertEqual((r["node"]["radius"], r["node"]["eps"]), (r["radius"], 0.004))
        self.assertEqual(r["uploads"][-2:], [[200, 120], [200, 120]])  # photo and relit, full size
        self.assertTrue(r["kept"])

    def test_relight_of_the_background_keeps_the_subject(self):
        r = self.r["relight_background"]
        self.assertEqual(r["tree"][1], ["Atelier relight", ["Relit light", "Original detail",
                                                            "Relight area"]])
        self.assertEqual(r["subject"], [240, 240, 240])
        self.assertNotEqual(r["background"], GREY)

    def test_iclight_says_what_is_missing_and_adds_nothing(self):
        self.assertEqual(self.r["iclight_missing"],
                         "IcLightMissing: IC-Light needs ComfyUI-IC-Light, its models and "
                         "BiRefNet; missing: iclight_sd15_fc.safetensors, "
                         "iclight_sd15_fbc.safetensors, "
                         "Realistic_Vision_V5.1_fp16-no-ema.safetensors, AtelierBiRefNet")
        self.assertEqual(self.r["iclight_missing_tree"], [["Photo", []]])

    def test_iclight_new_light_keeps_the_photo_s_detail_on_the_subject(self):
        r = self.r["iclight"]
        self.assertEqual(r["tree"], [["Photo", []],
                                     ["Atelier relight", ["Relit light", "New background",
                                                          "Original detail"]]])
        self.assertEqual(r["detail_masks"], ["Subject detail"])
        # IC-Light's own background, not blurred, where the photo's detail does not come back
        self.assertEqual(r["background_masks"], ["Background"])
        self.assertEqual(r["upload"], [960, 576])  # the 200 x 120 photo at IC-Light's size
        self.assertEqual((r["operation"], r["model"], r["seed"]),
                         ("relight_iclight", "Realistic_Vision_V5.1_fp16-no-ema.safetensors", 4))
        p = r["params"]
        self.assertEqual((p["iclight"], p["keep_background"], p["light_position"]),
                         ("iclight_sd15_fc.safetensors", False, "Right Light"))
        self.assertIn("warm haze", p["prompt"])
        self.assertIn("LightSource", r["types"])
        self.assertIn("AtelierBiRefNet", r["types"])

    def test_iclight_keeping_the_background_keeps_its_detail_everywhere(self):
        r = self.r["iclight_keep"]
        self.assertEqual(r["tree"][1], ["Atelier relight", ["Relit light", "Original detail",
                                                            "Relight area"]])
        self.assertEqual(r["detail_masks"], [])
        self.assertEqual(r["iclight"], "iclight_sd15_fbc.safetensors")
        self.assertEqual(r["outside"], GREY)  # limited to the subject

    def test_the_photo_is_never_changed(self):
        self.assertTrue(self.r["photo_kept"])


if __name__ == "__main__":
    unittest.main()
