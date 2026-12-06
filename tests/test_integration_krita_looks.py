"""Wardrobe, Hair and Expression inside the real Krita (fake engine): FLUX.2 Klein changes only
the region SAM 3 finds or the active selection, on its own layer over the untouched photo.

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


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaLooksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-looks-"))
        cls.result = run_krita_module("looks", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result.get("ok"), self.result.get("error"))
        self.r = self.result

    def test_a_neighbour_s_garment_that_grazes_the_region_is_not_added(self):
        n = self.r["neighbour"]
        self.assertTrue(n["new_part"])  # the person's own new garment is
        self.assertFalse(n["neighbour"])

    def test_the_who_mark_picks_the_person_without_being_the_mask(self):
        w = self.r["who"]
        x, y, width, height = w["right"]["region"]
        self.assertEqual((x, width), (120, 60))  # the right person's whole jacket, not the stroke
        self.assertGreater(height, 6)
        self.assertTrue(w["right"]["mark_kept"])  # kept to change the same person again
        self.assertEqual(w["none"]["region"][0], 10)  # no stroke: both jackets, as before
        self.assertEqual(w["none"]["region"][2], 170)
        self.assertIn("the mark touches no jacket", w["nobody"]["error"])
        self.assertNotIn("humanize", w["nobody"].get("ui_key") or "")

    def test_the_mark_picks_which_animals_or_objects_humanize_changes(self):
        w = self.r["humanize_which"]
        x, _y, width, _h = w["right"]["region"]
        self.assertEqual((x, width), (120, 60))  # only the marked cat, whole
        self.assertTrue(w["right"]["mark_kept"])
        self.assertEqual((w["both"]["region"][0], w["both"]["region"][2]), (10, 170))
        self.assertEqual((w["none"]["region"][0], w["none"]["region"][2]), (10, 170))
        self.assertEqual(w["nobody"]["error"], "NotMarked: the mark touches no cat: paint it on "
                         "the one to change, or clear it to change them all")
        self.assertEqual(w["nobody"]["ui_key"], "error_humanize_not_marked")

    def test_each_marked_thing_is_a_picture_for_the_vision_model(self):
        s = self.r["subject_pngs"]
        self.assertEqual((s["pointers"], s["lime"]), (["stroke", "stroke"], 2))
        self.assertEqual(s["selection"], ["outline"])  # the selection wins, as in the job
        self.assertEqual(s["nothing"], [])

    def test_the_new_clothes_and_hair_klein_painted_are_kept_whole(self):
        region = 20 * 20
        for kind, part in (("wardrobe", "jacket"), ("hair", "hair")):
            g = self.r[f"grown_{kind}"]
            self.assertEqual(g["sam"], [[f"{part}:8"]])  # on Klein's result, not the photo
            self.assertTrue(g["new_part"], kind)
            self.assertGreater(g["white"], region * 3, kind)
            self.assertFalse(g["far"], kind)  # only where the new part is
            self.assertGreater(g["added"], 0, kind)
        e = self.r["grown_expression"]  # a face keeps its place: no search on the result
        self.assertEqual((e["sam"], e["new_part"], e["added"]), ([], False, None))

    def test_humanize_finds_the_subject_and_gives_the_ticked_traits_at_the_strength(self):
        from krita_atelier.workbench import humanize as hz
        h = self.r["humanize"]
        self.assertEqual((h["layer"], h["operation"]), ("Humanized", "humanize"))
        self.assertTrue(h["kept"])  # the photo is never painted on
        self.assertEqual(h["sam"], [["cat:8"]])  # the fake records text:max objects
        p = h["params"]
        each = {"eyes": 75, "expression": 30, "face": 75, "limbs": 60, "posture": 55}
        self.assertEqual((p["kind"], p["strengths"], p["level"], p["keep"], p["room"],
                          p["found"]), ("animal", each, "strong", ["fur", "ears", "tail"], 0.1,
                                        "cat"))
        self.assertEqual(p["aspects"], ["eyes", "expression", "face", "limbs", "posture"])
        self.assertEqual(p["context"], 0.08)  # a tight crop: the subject fills what Klein sees
        medium = hz.Medium(False, "pencil sketch")
        self.assertEqual(p["medium"], {"photo": False, "words": "pencil sketch"})
        self.assertEqual(p["instruction"], hz.instruction("cat", "animal", each, medium=medium))
        self.assertIn(hz._ANIMAL["expression"][1], p["instruction"])  # its own, lower strength
        self.assertIn("pencil sketch style", p["instruction"])
        self.assertEqual(h["prompts"], [p["instruction"], ""])  # and the empty negative
        self.assertEqual(h["warnings"], ["humanize_shape_changed"])
        o = self.r["humanize_object"]
        self.assertEqual((o["keep"], o["aspects"], o["sam"], o["warnings"]),
                         ([], ["eyes", "expression", "face", "limbs"], 0, []))  # the selection: no SAM
        self.assertIn("humanize needs at least one trait to change", self.r["humanize_nothing"])

    def test_the_expression_s_intensity_reaches_klein_and_the_recipe(self):
        i = self.r["intensity"]
        self.assertEqual(i["recipe"], 5)
        self.assertTrue(any("a strong, exaggerated, very intense version of a warm, gentle smile"
                            in p for p in i["prompts"]), i["prompts"])

    def test_hair_changes_the_hair_sam_finds_with_room_around_it(self):
        h = self.r["hair"]
        self.assertEqual(h["tree"], [["Photo", []], ["New hair", ["New hair area"]]])
        self.assertEqual(len(h["sam"]), 2)  # the photo's hair, then the new hair in Klein's result
        self.assertTrue(all(prompts[0].startswith("hair:") for prompts in h["sam"]))
        self.assertEqual(h["inside"], self.r["generated"])
        self.assertEqual(h["outside"], [100, 100, 100])
        self.assertEqual((h["operation"], h["model"], h["seed"]), ("hair", KLEIN, 7))
        self.assertTrue(h["params"]["instruction"].startswith(
            "Change only the hair of the person in image 1 to a chin-length bob."))
        self.assertEqual(h["params"]["found"], "hair")
        # the fake SAM box (50, 30, 100, 60) grown by 10 % of its long side (10 px)
        self.assertEqual(h["params"]["region"], [40, 20, 120, 80])
        self.assertTrue(h["kept"])

    def test_variants_are_layers_in_a_group_only_the_first_shown(self):
        v = self.r["variants"]
        self.assertEqual(v["tree"], [["Photo", []],
                                     ["Atelier expression variants",
                                      ["New expression 1", "New expression 2",
                                       "New expression 3"]]])
        self.assertEqual(v["visible"], [True, False, False])
        self.assertEqual(v["seeds"], [10, 11, 12])
        self.assertEqual((v["edits"], v["sam"]), (3, 0))  # the selection: SAM is not asked
        self.assertEqual(v["region"], self.r["subject"])
        self.assertEqual(v["layer"], "New expression 1")

    def test_the_quality_judge_shows_the_best_variant_first_with_each_score(self):
        j = self.r["judged"]
        # identities 0.3, 0.8, 0.5 for seeds 10, 11, 12: seed 11 first
        self.assertEqual(j["seeds"], [11, 12, 10])
        self.assertEqual(j["scores"], [100, 76, 52])
        self.assertEqual(j["names"], ["New expression 1 (100)", "New expression 2 (76)",
                                      "New expression 3 (52)"])
        self.assertEqual(j["visible"], [True, False, False])
        self.assertEqual(j["layer"], "New expression 1 (100)")
        self.assertEqual((j["key"], j["warnings"]), ("measures", []))

    def test_without_the_judge_the_variants_keep_their_order_and_say_so(self):
        self.assertEqual(self.r["unjudged_warnings"],
                         ["the quality judge is not installed in ComfyUI: the variants are in "
                          "seed order"])

    def test_wardrobe_takes_a_garment_photo_as_image_2(self):
        w = self.r["wardrobe"]
        self.assertEqual(w["tree"], [["Photo", []], ["New clothes", ["New clothes area"]]])
        # the SAM canvas, the crop, the garment photo and Klein's result for the new garment
        self.assertEqual(w["uploads"], 4)
        self.assertIn("Change only the jacket of the person", w["instruction"])
        self.assertIn("the garment shown in image 2", w["instruction"])
        self.assertEqual(w["found"], "jacket")
        self.assertEqual(w["references"], 1)

    def test_wardrobe_never_removes_or_reduces_clothing(self):
        self.assertEqual(self.r["reduces"],
                         "ReducesClothing: Wardrobe changes clothes into other clothes; it never "
                         "removes or reduces them")
        self.assertTrue(self.r["tree_after_refusals"])

    def test_without_the_region_it_says_so(self):
        self.assertEqual(self.r["no_region"],
                         "NoRegion: the hair was not found: select it or describe it differently")

    def test_a_find_that_takes_the_whole_picture_is_refused(self):
        self.assertEqual(self.r["whole"],
                         "WholeImage: what was found for the dress covers almost the whole "
                         "picture: select it and try again")
        self.assertEqual(self.r["whole_beside"], 0.25)  # only the real find, a quarter
        self.assertEqual(self.r["whole_marked"], 1.0)  # marked by the user: it is the subject

    def test_the_photo_is_never_changed(self):
        self.assertTrue(self.r["photo_kept"])


if __name__ == "__main__":
    unittest.main()
