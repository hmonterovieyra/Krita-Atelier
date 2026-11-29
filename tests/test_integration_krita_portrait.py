"""Portrait inside the real Krita: faces and their parts found with the fake engine, the parts
as editable mask layers, the preview checked on the rendered projection, then applied to the
face or discarded.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"
PARTS = ["Mask: eyes", "Mask: eyebrows", "Mask: teeth", "Mask: lips", "Mask: nose",
         "Mask: skin", "Mask: under_eyes", "Mask: heal"]


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaPortraitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-portrait-"))
        cls.result = run_krita_module("portrait", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_faces_are_listed_with_whether_they_are_big_enough(self):
        self.assertEqual(self.r["faces"], [[1, [100, 100, 200, 200], True, 400]])
        self.assertEqual(self.r["small"], [[1, False]])  # a 100 px face is too small

    def test_parts_live_in_one_rect_and_outside_their_zone_are_dropped(self):
        # the fake SAM puts every part in the middle of the face: lips belong lower
        self.assertEqual(self.r["found"], ["eyebrows", "eyes", "nose", "skin"])
        self.assertEqual(self.r["rect"], [0, 60, 400, 340])  # the person's skin around the face
        self.assertEqual(self.r["mask_sizes"], [[400, 340]])
        self.assertEqual(self.r["original"], [400, 340])
        self.assertEqual(self.r["skin_rgb"], [170, 120, 100])

    def test_the_face_parser_gives_the_parts_when_comfyui_has_it(self):
        self.assertTrue(self.r["parsed_graphs"])
        # the lips SAM missed come from the parser; the eyes are the parser's eyes
        self.assertTrue({"eyes", "eyebrows", "nose", "lips", "skin"} <= set(self.r["parsed_found"]),
                        self.r["parsed_found"])
        self.assertEqual(self.r["parsed_eye"], [0, 255])
        self.assertNotIn("eyes", self.r["parsed_no_eyes"])  # the parser's "none" wins over SAM
        self.assertNotIn("under_eyes", self.r["parsed_no_eyes"])
        self.assertIn("eyebrows", self.r["parsed_no_eyes"])

    def test_the_masks_are_coloured_layers_on_top_shown_or_hidden(self):
        m = self.r["masks"]
        self.assertEqual(m["top"], ["Photo", "Atelier face 1 masks"])
        self.assertEqual(m["layers"], PARTS)  # every part, also one SAM did not find
        self.assertEqual(m["opacity"], [128])
        self.assertNotEqual(m["eyes_colour"], self.r["before"]["eyes"])  # tinted cyan
        self.assertEqual(self.r["masks_hidden"], [True, self.r["before"]["eyes"]])
        self.assertEqual(self.r["masks_stay_on_top"],
                         ["Photo", "Atelier face 1", "Atelier face 1 masks"])

    def test_each_control_changes_only_its_part(self):
        before, after = self.r["before"], self.r["after"]
        self.assertGreater(sum(after["eyes"]), sum(before["eyes"]))  # brighter eyes
        spread = lambda rgb: max(rgb) - min(rgb)  # noqa: E731
        self.assertGreater(spread(after["lips"]), spread(before["lips"]))  # more saturated
        self.assertGreater(after["skin"][0] - after["skin"][2],
                           before["skin"][0] - before["skin"][2])  # warmer
        self.assertEqual(after["outside"], before["outside"])
        self.assertEqual(self.r["live_eyes"], after["eyes"])  # on the canvas without a refresh
        self.assertEqual(self.r["shown"], ["Skin warmth", "Lips saturation", "Eyes brightness"])
        self.assertEqual(self.r["live_ids"], self.r["group"]["ids"])  # moved live, not rebuilt
        self.assertEqual(self.r["live_shown"], ["Eyes sharpness"])

    def test_skin_tone_and_lip_colour(self):
        before, tone, lips = self.r["before"], self.r["tone"], self.r["lips"]
        self.assertEqual(self.r["tone_shown"], ["Skin tone colour", "Skin tone lightness"])
        self.assertLess(sum(tone["skin"]), sum(before["skin"]) - 120)  # Monk 9 at 80 %
        self.assertEqual((tone["eyes"], tone["outside"]), (before["eyes"], before["outside"]))
        self.assertEqual(self.r["lips_shown"], ["Lips tint colour", "Lips tint lightness"])
        r, g, b = lips["lips"]
        self.assertGreater(r - g, 100)  # red lips
        self.assertEqual(lips["skin"], before["skin"])

    def test_realistic_tone_takes_klein_colours_on_the_original_skin(self):
        r = self.r["realistic"]
        self.assertEqual(r["size"], [200, 200])
        self.assertIn("Change the skin tone of the person in image 1 to medium brown", r["prompt"])
        self.assertGreaterEqual(r["inside_alpha"], 250)  # the skin's middle: full (faded edge)
        self.assertEqual(r["outside_alpha"], 0)
        self.assertEqual(self.r["real_shown"], ["Skin tone (realistic)"])
        for got, want in zip(self.r["real"]["skin"], self.r["fake_klein"]):
            self.assertLessEqual(abs(got - want), 3)
        self.assertEqual(self.r["real"]["outside"], self.r["before"]["outside"])

    def test_hold_to_compare_shows_the_photo(self):
        self.assertEqual(self.r["compare"], [True, self.r["before"]["eyes"]])
        self.assertNotEqual(self.r["compare_back"], self.r["before"]["eyes"])

    def test_edited_masks_are_read_back_and_the_preview_follows(self):
        e = self.r["edited"]
        self.assertEqual(e["parts"], ["lips", "skin"])  # the eyes' mask was erased
        self.assertEqual((e["version"], e["lower_lip"]), (1, 255))  # the painted lower lip
        self.assertEqual(self.r["edited_shown"], ["Lips brightness"])
        self.assertNotIn("Eyes brightness", self.r["edited_layers"])
        px = self.r["edited_px"]
        self.assertEqual(px["eyes"], self.r["before"]["eyes"])
        self.assertGreater(sum(px["lower_lip"]), sum(self.r["before"]["lips"]))

    def test_apply_bakes_one_layer_and_discard_leaves_the_photo(self):
        c = self.r["commit"]
        self.assertEqual((c["layer"], c["top"]), ("Retouched face", ["Photo", "Retouched face"]))
        self.assertEqual(c["lower_lip"], self.r["edited_px"]["lower_lip"])  # the retouch stays
        self.assertEqual(c["outside"], self.r["before"]["outside"])
        self.assertFalse(self.r["after_commit_discard"])
        self.assertEqual(self.r["discard"], [True, False, ["Photo"], self.r["before"]["eyes"]])

    def test_painted_spots_heal_from_the_skin_around(self):
        self.assertTrue(self.r["heal_empty"])  # the heal mask starts empty: the user paints it
        self.assertEqual(self.r["mole_before"], [80, 50, 40])
        self.assertEqual(self.r["heal_shown"], ["Under the eyes reduce"])
        self.assertEqual(self.r["heal_layers"][0], "Healed spots")  # at the bottom
        skin = self.r["healed"]["cheek"]
        self.assertEqual(skin, [170, 120, 100])  # outside the spot: as it was
        for got, want in zip(self.r["healed"]["mole"], skin):
            self.assertLess(abs(got - want), 12)  # the mole is gone: skin, its grain aside
        self.assertEqual(self.r["heal_commit"]["top"], ["Photo", "Retouched face"])
        self.assertEqual(self.r["heal_commit"]["mole"], self.r["healed"]["mole"])

    def test_under_the_eyes_takes_the_cheeks_shading(self):
        # the band was (120, 80, 105): darker and bluish; the cheek below is (170, 120, 100)
        under = self.r["healed"]["under_eye"]
        self.assertGreater(sum(under), 120 + 80 + 105 + 60)  # much lighter
        self.assertGreater(under[0] - under[2], 120 - 105 + 30)  # much less blue

    def test_the_tone_reaches_the_hair_and_stops_at_it(self):
        before, after = self.r["hairline_before"], self.r["hairline"]
        self.assertEqual(after["hair"], before["hair"])  # the hair keeps its colour
        for got, want in zip(after["gap"], after["skin"]):  # skin past SAM's edge toned too
            self.assertLessEqual(abs(got - want), 6)
        self.assertNotEqual(after["skin"], before["skin"])
        for point, rgb in self.r["hairline_commit"].items():  # Apply keeps it as it was shown
            for got, want in zip(rgb, after[point]):
                self.assertLessEqual(abs(got - want), 4, point)


if __name__ == "__main__":
    unittest.main()
