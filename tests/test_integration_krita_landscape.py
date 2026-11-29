"""Landscape inside the real Krita: areas found with the fake engine, their masks as layers, the
preview checked on the rendered projection (a cable across the sky kept), applied or discarded.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

WATER = (70, 110, 150)  # tests/krita/landscape.py

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaLandscapeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-landscape-"))
        cls.result = run_krita_module("landscape", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_only_the_asked_areas_are_looked_for(self):
        f = self.r["found"]
        self.assertEqual(f["areas"], ["sky", "water"])
        self.assertEqual(f["concepts"], ["sea:12", "sky:12", "water:12"])
        self.assertEqual(f["rect"], [0, 0, 240, 180])

    def test_the_sky_mask_covers_thin_cables_and_leaves_thick_poles_out(self):
        # a cable (and what a clean up left of it) showed as a line through a new sky
        self.assertEqual(self.r["refined"], {"sky": 255, "cable": 255})
        self.assertEqual(self.r["thick"], {"pole": 0, "cable": 255, "sky": 255})

    def test_masks_are_layers_on_top(self):
        m = self.r["masks"]
        self.assertEqual(m["top"], ["Photo", "Atelier landscape masks"])
        self.assertEqual(m["layers"], ["Mask: water", "Mask: vegetation", "Mask: sky"])
        self.assertEqual(self.r["masks_on_top"],
                         ["Photo", "Atelier landscape", "Atelier landscape masks"])

    def test_each_area_changes_only_itself(self):
        before, after = self.r["before"], self.r["after"]
        self.assertEqual(self.r["shown"], ["Vegetation saturation", "Water hue"])
        spread = lambda rgb: max(rgb) - min(rgb)  # noqa: E731
        self.assertGreater(spread(after["trees"]), spread(before["trees"]))  # greener
        self.assertNotEqual(after["water"], before["water"])
        self.assertEqual((after["sky"], after["cable"]), (before["sky"], before["cable"]))
        # the canvas shows it at once, without anyone forcing a refresh (reported: the
        # vegetation's sliders changed nothing on screen)
        self.assertEqual(self.r["live_trees"], after["trees"])

    def test_a_new_sky_covers_the_cable_and_leans_the_light(self):
        self.assertIn("Replace the sky in image 1 with a warm orange and pink sunset", self.r["prompt"])
        self.assertEqual(self.r["sky_shown"], ["New sky", "Sky light"])
        new = self.r["new_sky"]
        self.assertEqual(new["sky"], self.r["fake_klein"])
        self.assertEqual(new["cable"], self.r["fake_klein"])  # no line through the new sky
        self.assertGreater(new["trees"][0], self.r["before"]["trees"][0])  # warmer: sunset light
        self.assertEqual(self.r["compare"], [True, self.r["before"]["sky"]])

    def test_a_new_water_and_the_users_own_sky(self):
        self.assertIn("Replace the water in image 1 with a stormy turbulent sea",
                      self.r["water_prompt"])
        self.assertEqual(self.r["own_warmth"], 28)  # an orange photo: warm light
        self.assertEqual(self.r["own_shown"], ["New sky", "New water", "Sky light"])
        own = self.r["own"]
        self.assertEqual(own["sky"], [240, 140, 60])  # the user's photo fills the sky
        self.assertEqual(own["cable"], [240, 140, 60])
        self.assertNotEqual(own["water"], self.r["before"]["water"])

    def test_what_a_clean_up_removed_over_the_sky_joins_it(self):
        self.assertTrue(self.r["follow_unchanged"])  # nothing cleaned: the same scene
        self.assertEqual(self.r["follow"], {"version": 1, "lamp_in_sky": 255, "lamp_on_trees": 0,
                                            "layer": 255, "sky": 255})

    def test_each_detection_is_kept_as_a_piece(self):
        self.assertEqual(self.r["found_pieces"], {"sky": [["sky", True]],
                                                  "water": [["water", True], ["sea", True]]})

    def test_a_piece_left_out_put_back_or_touched(self):
        p = self.r["pieces"]
        self.assertEqual(p["start"], [255, 255])
        self.assertEqual(p["left_out"], [[0, 255], False])  # only that piece goes
        self.assertEqual(p["left_back"], [255, 255])
        self.assertEqual(p["touched"], [1])  # the eraser dab touched the right piece only

    def test_refine_edge_grows_shrinks_feathers_and_goes_back(self):
        r = self.r["refine"]  # water from row 120: rows 110, 118 outside, 122, 130 inside
        self.assertEqual(r["base"], [0, 0, 255, 255])
        self.assertGreater(r["grow"][1], 0)  # the edge moved up
        self.assertLess(r["shrink"][2], 200)  # and down (about 3 px on this 240 px mask)
        self.assertTrue(0 < r["feather"][1] < 255 and 0 < r["feather"][2] < 255)  # soft
        self.assertLess(r["feather_hard"][1], r["feather"][1])  # harder before feathering
        self.assertEqual(r["back"], r["base"])  # always from the base: never cumulative
        self.assertEqual(r["colour"], [200, 0, 230])  # BGR of the water's mask colour
        self.assertEqual(r["read"], 0)  # read back like any edited mask

    def test_a_softened_mask_edge_fades_the_change(self):
        self.assertEqual(self.r["soft_mask"][0], 0)
        self.assertTrue(100 < self.r["soft_mask"][1] < 160)  # half way: kept graded
        self.assertEqual(self.r["soft_mask"][2], 255)
        water = list(WATER)
        far, half, full = self.r["soft_water"]
        shift = lambda rgb: sum(abs(a - b) for a, b in zip(rgb, water))  # noqa: E731
        self.assertLess(shift(far), shift(half))
        self.assertLess(shift(half), shift(full))

    def test_edited_masks_then_apply_or_discard(self):
        self.assertEqual(self.r["edited"], {"areas": ["sky", "vegetation"], "version": 1})
        self.assertEqual(self.r["edited_shown"], ["Vegetation saturation"])
        c = self.r["commit"]
        self.assertEqual((c["layer"], c["top"]),
                         ("Retouched landscape", ["Photo", "Retouched landscape"]))
        self.assertEqual(c["trees"], self.r["after"]["trees"])
        self.assertEqual(c["water"], self.r["before"]["water"])  # its mask was erased
        self.assertEqual(self.r["discard"], [True, False, ["Photo"], self.r["before"]["water"]])


    def test_a_clean_up_after_the_new_sky_goes_under_it(self):
        # reported on a real photo: cables cleaned after a new sky showed as lines across it
        self.assertEqual(self.r["clean_after_sky_top_before"][-1], "Cleaned · Photo")
        c = self.r["clean_after_sky"]
        self.assertEqual(c["cable_before"], [240, 140, 60])  # covered even before the clean up
        self.assertEqual(c["cable"], c["sky"])  # cleaned: the new sky where it was
        self.assertEqual(c["sky"], [240, 140, 60])
        top = c["top"]
        self.assertLess(top.index("Cleaned · Photo"), top.index("Atelier landscape"))


    def test_a_cable_klein_drew_again_is_filled_with_the_new_sky(self):
        k = self.r["klein_cable"]
        self.assertEqual((k["gap"], k["no_gap"]), (255, 0))  # the analysis knows where it was
        self.assertEqual(k["sky"], [240, 140, 60])
        # no line through the new sky: the fill's averaging is a level or two off at most
        self.assertTrue(all(abs(c - k) <= 3 for c, k in zip(k["cable"], k["sky"])), k)


if __name__ == "__main__":
    unittest.main()
