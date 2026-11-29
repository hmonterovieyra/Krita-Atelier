"""Technique mixing with weights and per-region masks inside the real Krita (fake engine).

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
class KritaTechniqueMixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-mix-"))
        cls.result = run_krita_module("mix", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def test_one_named_layer_per_technique_mixed_by_opacity(self):
        m = self.r["mix"]
        self.assertEqual([layer[0] for layer in m["layers"]],
                         ["Technique: Oil impasto", "Technique: Watercolor"])
        self.assertEqual([layer[1] for layer in m["layers"]], [255, 77])  # 70 % / 30 %
        self.assertEqual(m["top_level"],
                         ["Background", "Technique: Oil impasto", "Technique: Watercolor"])
        self.assertTrue(m["unchanged"])

    def test_region_masks_limit_each_technique(self):
        first, second = self.r["mix"]["layers"][0][2], self.r["mix"]["layers"][1][2]
        self.assertEqual((first["left"], first["right"]), (0, 255))   # background
        self.assertEqual((second["left"], second["right"]), (255, 0))  # subject
        self.assertEqual(first["name"], "Region: background")
        self.assertEqual(second["name"], "Region: subject")

    def test_each_technique_prompt_reaches_the_engine(self):
        m = self.r["mix"]
        self.assertEqual(m["graphs"], 2)
        texts = [" ".join(graph) for graph in m["prompts"]]
        self.assertTrue(any("thick oil paint impasto" in text for text in texts), texts)
        self.assertTrue(any("loose watercolor washes" in text for text in texts), texts)
        self.assertTrue(all("a woman in a red dress" in text for text in texts), texts)

    def test_progress_reports_each_generation_and_the_layer_stage(self):
        self.assertEqual(self.r["mix"]["events"],
                         [["generate", 0, 3], ["generate", 1, 3], ["layers", 2, 3]])

    def test_recipe_records_techniques_weights_regions_and_seeds(self):
        recipe = self.r["mix"]["recipe"]
        self.assertEqual(recipe["operation"], "technique_mix")
        self.assertEqual([(t["technique"], t["weight"], t["region"], t["seed"])
                          for t in recipe["techniques"]],
                         [("oil_impasto", 0.7, "background", 5),
                          ("watercolor", 0.3, "subject", 5)])
        self.assertEqual(self.r["recipes"], [{"operation": "technique_mix", "count": 2}])

    def test_clear_removes_only_the_technique_layers(self):
        self.assertEqual(self.r["clear"], [True, False])
        self.assertEqual(self.r["after_clear"], ["Background"])

    def test_canvas_source_repaints_the_visible_image_once_per_technique(self):
        c = self.r["canvas"]
        self.assertEqual(c["layers"], [["Technique: Oil impasto", 255], ["Technique: Watercolor", 77]])
        self.assertEqual(c["uploads"], [[200, 160]])  # the canvas once; no style image by default
        for types in c["types"]:
            self.assertIn("VAEEncode", types)
            self.assertNotIn("EmptyLatentImage", types)
        self.assertEqual(c["denoise"], [0.4, 0.4])
        self.assertEqual(c["params"], {"source": "canvas", "strength": 0.4})
        self.assertTrue(c["mark_visible"])  # hidden while the canvas is read, shown again
        self.assertTrue(c["unchanged"])

    def test_by_default_each_painter_keeps_its_own_technique(self):
        # a generated example as style image made every painter the same flat illustration
        c = self.r["canvas"]
        self.assertEqual(c["style"], [None, None])
        self.assertEqual(c["examples"], [])
        self.assertEqual(c["recipe_styles"], [False, False])

    def test_a_style_image_is_an_option_for_graphic_styles(self):
        k = self.r["canvas_kept"]
        self.assertEqual(k["style"], ["strong style transfer", 0.6])
        self.assertEqual((k["examples"], k["style_param"]), (1, 0.6))
        self.assertEqual(self.r["canvas_cached_examples"], 0)
        self.assertIn("style", self.r["canvas_bad_style"])

    def test_the_repaint_prompt_names_the_style_and_what_the_canvas_shows(self):
        # the painter or style comes first, with its own technique, then what the canvas shows
        prompts = self.r["canvas"]["prompts"]
        self.assertTrue(prompts[0].startswith("Oil impasto painting, thick oil paint impasto"), prompts)
        self.assertTrue(prompts[1].startswith("Watercolor painting, loose watercolor washes"), prompts)
        self.assertEqual(self.r["canvas_kept"]["prompt"],
                         "painting in the style of Vincent van Gogh, swirling impasto brushstrokes, "
                         "vibrant complementary colors, expressive rhythmic lines, a cat on a sofa")

    def test_a_painter_lends_the_technique_never_their_own_face(self):
        # "painting by <painter>" put the painter's self-portrait over the people in the photo
        negative = self.r["canvas_kept"]["negative"]
        self.assertIn("self-portrait, portrait of Vincent van Gogh, face of Vincent van Gogh",
                      negative)
        self.assertIn("photorealistic", negative)  # the usual negative stays
        for style_negative in self.r["canvas"]["negatives"]:  # a style has no face to avoid
            self.assertNotIn("self-portrait", style_negative)

    def test_people_get_a_lighter_repaint_than_the_rest(self):
        # a strong repaint redraws faces as other people; the people get the light one
        p = self.r["canvas_people"]
        self.assertEqual(p["detect_prompts"], [["person:8"]])
        self.assertEqual(p["detect_image"], [p["canvas"]])  # the uploaded canvas, once
        self.assertEqual(p["denoises"], [0.4, 0.8])
        self.assertTrue(p["composite"])
        self.assertIn(p["people_mask"], p["uploads"])
        self.assertEqual(p["params"], {"people_strength": 0.4, "people_found": 1})
        self.assertEqual(p["events"], [["segment", 0, 3], ["generate", 1, 3], ["layers", 2, 3]])
        self.assertEqual(p["layers"], 1)  # still one layer per technique

    def test_people_are_painted_by_the_people_model_and_the_rest_by_the_art_model(self):
        t = self.r["canvas_two_models"]
        self.assertEqual(t["checkpoints"], ["RealVisXL_V5.0_fp16.safetensors",
                                            "PaintersCheckpoint_1.1.safetensors"])
        self.assertEqual(t["faces_in_both"], [True, True])  # both passes keep the faces
        self.assertEqual(t["detect_prompts"], ["face:8", "person:8"])
        self.assertEqual(t["centre"], [10, 200, 200])  # the person: the people model
        self.assertEqual(t["corner"], [150, 60, 160])  # the background: the art model
        self.assertEqual(t["params"], {"people_checkpoint": "PaintersCheckpoint_1.1.safetensors",
                                       "people_found": 1})
        self.assertEqual(t["layers"], 1)  # still one layer per technique
        self.assertEqual(t["events"], [["segment", 0, 3], ["generate", 1, 3], ["layers", 2, 3]])
        n = self.r["canvas_two_models_nobody"]
        self.assertEqual((n["repaints"], n["people_checkpoint"]), (1, None))  # nobody: one pass

    def test_each_real_face_guides_the_repaint_where_it_is(self):
        # the full repaint redraws faces as other people; each face crop keeps its person
        f = self.r["canvas_faces"]
        self.assertEqual(f["detect_prompts"], [["face:8"]])
        self.assertEqual((f["adapter"], f["adapter_file"]),
                         (0.6, "ip-adapter-plus-face_sdxl_vit-h.safetensors"))
        names = [name for name, _ in f["uploads"]]
        self.assertIn(f["attn_mask"], names)
        self.assertTrue(any("face" in name for name in names), names)
        sizes = dict(f["uploads"])
        canvas = next(size for name, size in f["uploads"] if "canvas" in name)
        self.assertEqual(sizes[f["attn_mask"]], canvas)  # the mask covers the whole repaint
        self.assertEqual(f["denoises"], [0.8])  # people get the full technique
        self.assertEqual(f["params"], {"face_identity": 0.6, "faces_found": 1})
        self.assertIn("face", self.r["canvas_bad_faces"])

    def test_without_people_the_canvas_is_repainted_once(self):
        n = self.r["canvas_nobody"]
        self.assertEqual((n["denoises"], n["composite"], n["people_found"]), ([0.8], False, 0))
        light = self.r["canvas_light"]
        self.assertEqual((light["detections"], light["people_strength"]), (0, None))
        self.assertIn("people", self.r["canvas_bad_people"])

    def test_fidelity_keeps_the_canvas_edges_at_a_high_strength(self):
        k = self.r["canvas_kept"]
        self.assertIn("ControlNetApplyAdvanced", k["types"])
        self.assertIn("Canny", k["types"])
        self.assertEqual((k["control"], k["denoise"], k["fidelity"]), (0.7, 0.85, 0.7))
        self.assertEqual(k["canny"], [0.1, 0.3])  # dark, smoky areas keep their edges too
        self.assertIsNone(k["plain_fidelity"])
        self.assertIn("fidelity", self.r["canvas_bad_fidelity"])

    def test_canvas_source_rejects_an_empty_canvas_and_a_bad_strength(self):
        self.assertIn("empty", self.r["canvas_blank"])
        self.assertEqual(self.r["canvas_blank_graphs"], 0)
        self.assertIn("strength", self.r["canvas_bad_strength"])

    def test_bad_inputs_fail_before_any_engine_call(self):
        errors = self.r["errors"]
        self.assertIn("prompt", errors["no_prompt"])
        self.assertIn("technique", errors["no_choices"])
        self.assertIn("not_a_technique", errors["unknown_technique"])
        self.assertIn("sky", errors["unknown_region"])
        self.assertIn("200x160", errors["bad_mask"])
        self.assertEqual(self.r["errors_graphs"], 0)


if __name__ == "__main__":
    unittest.main()
