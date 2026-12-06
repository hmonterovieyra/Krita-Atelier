"""Krita operations (generate, remove, expand, upscale, add object) inside the real Krita.

Skipped unless ATELIER_KRITA_IT=1 (fake engine). The real end-to-end `generate` also needs
ATELIER_COMFY_IT=1 and the ComfyUI server at http://127.0.0.1:8188.
"""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from krita_atelier.operations import plan
from krita_atelier.prompting import klein_text as kt

from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"
COMFY = os.environ.get("ATELIER_COMFY_IT") == "1"
REFINE_STACK = ["Cast shadow", "Contact shadow", "Added object", "Lamp rim light"]


def names(tree):
    return [(n["name"], n["type"]) for n in tree]


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaOperationsFakeEngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-ops-"))
        cls.result = run_krita_module("operations_fake", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.steps = self.result["steps"]

    def assert_existing_layers_untouched(self, step):
        before, after = self.steps[step]["before"], self.steps[step]["after"]
        for name, content in before.items():
            self.assertEqual(after[name], content, f"{step} changed layer {name!r}")

    def assert_recipe(self, step):
        s = self.steps[step]
        self.assertEqual(s["recipe_operation"], step)
        self.assertTrue(s["recipe_path"].endswith(f"-{step}.json"), s["recipe_path"])
        self.assertIn(os.sep + "Krita Atelier" + os.sep + "Recipes" + os.sep + "ops · ",
                      s["recipe_path"])  # in the Pictures folder, never next to the photo
        self.assertEqual(s["warnings"], [])

    def test_generate_adds_layer_at_document_size_with_references(self):
        s = self.steps["generate"]
        self.assertEqual((s["layer"], s["top_level"]), ("Generated", ["Background", "Generated"]))
        self.assertEqual(s["pixel"], [30, 90, 200, 255])
        graph = s["graphs"][0]
        self.assertEqual(graph["inputs"]["EmptyLatentImage"]["width"], 200)
        self.assertEqual(graph["inputs"]["EmptyLatentImage"]["height"], 160)
        self.assertEqual(graph["inputs"]["IPAdapterAdvanced"]["weight"], 0.4)
        self.assertEqual(graph["inputs"]["KSampler"]["steps"], 3)
        self.assertEqual([u["size"] for u in s["uploads"]], [[16, 16]])
        self.assert_existing_layers_untouched("generate")
        self.assert_recipe("generate")

    def test_generate_recipe_records_inputs(self):
        recipe = self.result["recipe_generate"]
        self.assertEqual((recipe["seed"], recipe["user_prompt"]), (11, "a quiet harbour at dawn"))
        self.assertEqual((recipe["params"]["width"], recipe["params"]["height"]), (200, 160))
        self.assertEqual(recipe["references"][0]["weight"], 0.4)
        self.assertTrue(recipe["references"][0]["path"].endswith("ref.png"))
        self.assertEqual(recipe["analysis"][0]["data"], {"subjects": ["harbour"]})
        self.assertEqual(recipe["interview"]["color"], "bw")
        self.assertEqual(recipe["version"], 2)

    def test_generate_with_reference_roles(self):
        roles = self.result["roles"]
        for node in ("DepthAnythingV2Preprocessor", "LoadImageMask", "ControlNetApplyAdvanced"):
            self.assertIn(node, roles["types"])
        self.assertEqual(roles["adapter"]["weight_type"], "style transfer")
        self.assertEqual(roles["control"]["strength"], 0.7)
        positive = roles["prompts"][0]
        self.assertTrue(positive.endswith(", color palette of red, misty nostalgic light"), positive)
        # the style photo and the depth photo are uploaded, the palette photo is only read; the
        # region mask goes at the generation size
        self.assertEqual([u["size"] for u in roles["uploads"]], [[16, 16], [200, 160], [16, 16]])
        self.assertEqual([(r.get("role"), r.get("region")) for r in roles["references"]],
                         [("style", True), ("structure", None), ("palette", None)])

    def test_klein_add_keeps_only_what_it_added_whole(self):
        a = self.result["klein"]["add"]
        self.assertEqual((a["layer"], a["area"], a["kept"]),
                         ("Added object", "Added object area", "added"))
        self.assertEqual(a["mark_inside_crop"], [True] * 4)
        # the figure is kept whole, past the mark above and below it
        self.assertEqual((a["figure_inside_mark"], a["figure_above_mark"], a["figure_below_mark"]),
                         (255, 255, 255))
        self.assertEqual((a["stray"], a["beside"]), (0, 0))  # nothing else of the repaint
        self.assertEqual(a["sam_boxes"], [1])  # SAM completes the object inside its box

    def test_klein_edit_adds_an_edited_layer_from_the_canvas_and_three_references(self):
        e = self.result["edit"]
        self.assertTrue(e["empty_error"].startswith("EmptyCanvasError"), e["empty_error"])
        self.assertEqual((e["layer"], e["top_level"]), ("Edited", ["Background", "Photo", "Edited"]))
        for node in ("UnetLoaderGGUF", "ReferenceLatent", "SamplerCustomAdvanced"):
            self.assertIn(node, e["types"])
        self.assertEqual(e["prompts"], ["make it a watercolor", ""])
        self.assertEqual((e["latent"]["width"], e["latent"]["height"]), (1248, 832))
        # the canvas at the edit size, then the first three references (16 px test images)
        self.assertEqual(e["uploads"], [[1248, 832], [16, 16], [16, 16], [16, 16]])
        self.assertEqual(e["warnings"], ["references_limited"])
        self.assertEqual(e["bounds"], [0, 0, 300, 200])
        self.assertEqual(e["pixel"], [30, 90, 200, 255])
        self.assertEqual(e["recipe"], {"operation": "edit", "seed": 4, "references": 3, "path": True})

    def test_develop_with_klein_keeps_its_light_under_the_live_develop_group(self):
        d = self.result["develop_klein"]
        p = d["plain"]
        self.assertEqual((p["top"], p["children"]),
                         ("Atelier develop (Klein)", ["Relit light", "Original detail"]))
        self.assertEqual((p["operation"], p["model"]), ("develop_klein", "flux-2-klein-4b-Q4_K_M.gguf"))
        self.assertTrue(p["prompt"].startswith("Develop image 1 as a photograph: a natural HDR"))
        u = d["under_live"]
        # a new run replaces the last one; the live sliders stay on top to fine-tune it
        self.assertEqual(u["order"][-2:], ["Atelier develop (Klein)", "Atelier develop"])
        self.assertEqual(u["order"].count("Atelier develop (Klein)"), 1)
        self.assertEqual(u["goals"], ["sky"])
        self.assertIn("open up the shadows", u["prompt"])
        self.assertNotIn("detail", u["prompt"].split(":")[1].split(".")[0])
        self.assertTrue(d["nothing"].startswith("ValueError: developing with Klein needs"))

    def test_cleanup_with_klein_is_told_what_to_remove_and_keeps_only_what_it_changed(self):
        k = self.result["cleanup"]["klein"]
        ch = k["change"]
        self.assertEqual((ch["pole"], ch["cable"], ch["sky"], ch["far"]), (255, 255, 0, 0))
        self.assertGreater(ch["edge"], 0)  # grown a little, so the pole's edge goes too
        self.assertTrue(0.1 <= ch["share"] <= 0.25, ch)  # the pole and the cable, not the sky
        # Klein's lighter sky is brought back to the photo's where it replaces the pole
        for got in (ch["pole_colour"], ch["cable_colour"]):
            self.assertTrue(all(abs(a - b) <= 4 for a, b in zip(got, [120, 160, 220])), ch)
        self.assertEqual(k["unchanged"], 0.0)
        r = k["result"]
        self.assertEqual((r["layer"], r["children"]), ("Cleaned", ["Cleaned area"]))
        self.assertEqual(r["pixel"], [30, 90, 200])  # the fake Klein's colour
        self.assertEqual(r["area"], 255)  # it changed everything: the whole photo is kept
        self.assertTrue(r["prompt"].startswith(
            "Remove from the photo: the power lines, electric cables and wires; the utility "
            "poles; a red kiosk. "), r["prompt"])
        self.assertEqual((r["operation"], r["model"], r["seed"], r["changed"]),
                         ("cleanup", "flux-2-klein-4b-Q4_K_M.gguf", 5, 1.0))
        self.assertEqual(r["things"], ["the power lines, electric cables and wires",
                                       "the utility poles", "a red kiosk"])
        self.assertTrue(k["nothing_ticked"].startswith("ValueError: clean up needs at least one"))
        self.assertEqual(k["same"]["layers_added"], 0)
        self.assertTrue(k["same"]["error"].startswith("NothingChanged: "), k["same"])

    def test_cleanup_finds_clutter_into_its_mark_then_fills_it_with_mat_in_tiles(self):
        c = self.result["cleanup"]
        self.assertEqual(c["find_poles"], {"utility pole": 1})
        self.assertEqual(c["mark"], {"name": "Atelier mark: cleanup", "centre": 255, "corner": 0})
        self.assertEqual(c["find_cables"], {"power line": 1, "cable": 1})  # a plain sky: no lines
        ln = c["lines"]
        self.assertEqual(ln["counts"].get("lines"), 2)  # the cable, cut in two by the pole
        self.assertNotIn("sky", ln["counts"])  # the sky is only where cables are looked for
        self.assertIn("lines", ln["labels"])
        # thin in, thick out; a line on the ground (a curb, a window frame) is not a cable
        self.assertEqual((ln["on_cable"], ln["pole"], ln["ground"]), (255, 0, 0))
        # each instance found is a piece, named by its kind, cut to its box
        [pole] = c["poles_pieces"]
        self.assertEqual((pole["label"], pole["included"]), ("poles", True))
        self.assertEqual(pole["size"], pole["box"][2:])
        self.assertTrue(0 < pole["box"][2] < 1200 and 0 < pole["box"][3] <= 500, pole)
        self.assertEqual(c["cables_pieces"], ["cables", "cables"])  # both concepts are cables
        # 8 missed cables; the sky is asked too: cables are also looked for as lines in it
        self.assertEqual(c["find_prompts"], ["power line:40", "cable:40", "sky:40"])
        self.assertTrue(c["find_unknown"].startswith("ValueError: unknown clutter categories"))
        k = c["clean"]
        self.assertEqual((k["layer"], k["children"]), ("Cleaned", ["Cleaned area"]))
        self.assertEqual(k["filled"], [90, 200, 120])  # the fake MAT colour
        self.assertEqual(k["area"], [255, 0])  # only the mark (grown a little) changes
        self.assertEqual((k["tiles"], k["recipe_tiles"]), (3, 3))  # 1200 px wide: three tiles
        self.assertEqual(k["model"], "MAT_Places512_G_fp16.safetensors")
        self.assertFalse(k["mark_left"])  # the mark is consumed
        self.assertEqual(c["corner_tiles"], 1)  # tiles without anything to fill are skipped
        self.assertEqual(c["corner_filled"], [90, 200, 120])
        self.assertEqual(c["no_selection"],
                         "ValueError: clean up needs a mark or a selection over what to remove")
        # MAT fills unless LaMa is chosen, even when LaMa is installed; LaMa chosen but missing
        # says so instead of filling with another model
        self.assertEqual(c["lama_missing"],
                         "ValueError: LaMa is not installed: put big-lama.pt in ComfyUI's models/inpaint")
        self.assertEqual(c["installed_default"], "MAT_Places512_G_fp16.safetensors")
        self.assertEqual(c["lama"], {"graph": "big-lama.pt", "recipe": "big-lama.pt",
                                     "filled": [90, 200, 120],
                                     "default_recipe": "MAT_Places512_G_fp16.safetensors"})
        self.assertEqual(c["as_remove"], {"layer": "Removed object", "children": ["Removed area"],
                                          "operation": "remove", "filled": [90, 200, 120],
                                          "remove_mark_left": False})
        w = c["wide"]  # a large photo is filled at 2048 px and scaled back
        self.assertEqual(w["working_size"], [2048, 280])
        self.assertEqual(w["filled"], [90, 200, 120])
        self.assertEqual(w["bounds"], [0, 0, 2200, 300])

    def test_integrate_marks_a_layer_by_its_mask_or_its_paint(self):
        r = self.result["integrate_layer"]
        self.assertEqual(r["pasted"], {"name": "Atelier mark: integrate", "inside": 255,
                                       "outside": 0, "old": 0})  # replaces what was marked
        self.assertEqual(r["masked"], {"inside": 255, "outside": 0})  # Add's mask, not its pixels
        self.assertTrue(r["empty"].startswith("EmptyLayer"), r["empty"])

    def test_remove_takes_the_objects_shadow_away_from_the_light(self):
        r = self.result["remove_shadow"]
        left = r["left"]  # lit from the left: the shadow lies on the ground to the right
        self.assertEqual((left["object"], left["right_low"], left["base"]), (255, 255, 255))
        self.assertEqual((left["left"], left["high_right"]), (0, 0))
        top = r["top"]  # lit from above: only the base, nothing far to the right
        self.assertEqual((top["object"], top["base"], top["right_low"]), (255, 255, 0))
        self.assertGreater(left["box"][2], top["box"][2])
        self.assertTrue(r["empty"].startswith("ValueError"), r["empty"])

    def test_straighten_measures_with_geocalib_then_levels_on_a_layer(self):
        s = self.result["straighten"]
        m = s["measure"]
        self.assertEqual((m["roll"], m["key"]), (10.0, "calibration"))
        self.assertEqual(m["types"], ["AtelierGeoCalib", "LoadImage"])
        self.assertEqual(m["sent"], [1024, 512])  # measured on a copy, long side 1024
        self.assertEqual(m["focal"], 1000.0)  # the focal length back in document pixels
        lv = s["level"]
        self.assertEqual(lv["name"], "Straightened")
        self.assertEqual(lv["on_line"], [True, True, True])  # the horizon level now
        self.assertEqual(lv["corners"], [255] * 4)  # zoomed: no empty corner
        self.assertGreater(lv["zoom"], 1.0)
        self.assertTrue(s["neither"].startswith("ValueError"), s["neither"])
        f = s["fill"]  # no zoom: the empty corners are inpainted on a layer of their own
        self.assertEqual(f["top"], ["Straightened", "Straightened corners"])
        self.assertEqual((f["zoom"], f["fill"]), (1.0, True))
        self.assertEqual((f["corner"], f["middle"]), (255, 0))  # only the corners change
        self.assertIn("INPAINT_ApplyFooocusInpaint", f["graph"])
        self.assertTrue(s["missing"].startswith("GeoCalibMissing"), s["missing"])

    def test_points_ask_sam_what_they_touch_and_leave_out(self):
        p = self.result["points"]
        self.assertTrue(p["none"].startswith("NoPoints"), p["none"])  # no point: a refusal
        self.assertEqual(p["on_top"], "Atelier points")
        [[(px, py)], [(nx, ny)]] = p["read"]  # each dot's middle, within the grid's step
        self.assertTrue(abs(px - 1200) <= 5 and abs(py - 500) <= 5, p["read"])
        self.assertTrue(abs(nx - 300) <= 5 and abs(ny - 200) <= 5, p["read"])
        f = p["found"]
        # the document (2400 px) is seen by SAM at the working size: the points are scaled
        width, height = plan.fit_long_side(2400, 1000, plan.MAX_SIDE)
        sx, sy = width / 2400, height / 1000
        self.assertEqual(json.loads(f["positive"]), [{"x": round(px * sx), "y": round(py * sy)}])
        self.assertEqual(json.loads(f["negative"]), [{"x": round(nx * sx), "y": round(ny * sy)}])
        self.assertFalse(f["text"])  # points alone, no prompt
        self.assertEqual(f["size"], [2400, 1000])  # the mask back at document size
        x, y, w, h = f["bbox"]  # the fake SAM's middle box
        self.assertTrue(abs(x - 600) <= 3 and abs(y - 250) <= 3 and abs(w - 1200) <= 4
                        and abs(h - 500) <= 4, f["bbox"])
        self.assertFalse(f["layer_left"])  # found: the points are gone
        self.assertTrue(f["mark_shown"])  # hidden from SAM only while it looked
        self.assertEqual(p["piece"]["label"], "picked")  # cut to the mask's rect (x 600-1800)
        px, py, pw, ph = p["piece"]["box"]
        self.assertTrue(px == 0 and abs(py - 250) <= 5 and pw == 1200 and abs(ph - 500) <= 8,
                        p["piece"])
        self.assertTrue(p["outside"])  # nothing of it in that mask's rect: no piece

    def test_integrate_adds_a_contact_shadow_away_from_the_light(self):
        sh = self.result["integrate"]["shadow"]
        self.assertEqual(sh["top"], "Contact shadow")  # its own layer, to dose with its opacity
        self.assertGreater(sh["right_low"], 0)  # lit from the left: on the ground to the right
        self.assertEqual((sh["left"], sh["on_object"], sh["high_right"]), (0, 0, 0))
        self.assertGreater(sh["base"], 0)  # the contact under the base
        self.assertTrue(sh["recipe"])

    def test_integrate_matches_the_colour_then_repaints_with_room_for_shadows(self):
        s = self.result["integrate"]["sdxl"]
        self.assertEqual(s["layer"], "Integrated object")
        self.assertEqual(s["top_level"][-3:], ["Object", "Integrated colour", "Integrated object"])
        self.assertEqual(s["colour_children"], ["Integrated colour area"])
        r, g, b, a = s["colour_inside"]
        self.assertGreater(b, 100)  # the yellow (blue 20) took the beige surroundings (blue 150)
        self.assertEqual(s["colour_mask"], [255, 0])  # only the object is recoloured
        name, near, far = s["object_mask"]
        self.assertEqual(name, "Integrated object area")
        self.assertGreater(near, 0)  # 5 px outside the object: room for its contact shadow
        self.assertEqual(far, 0)
        self.assertEqual(s["denoise"], 0.4)
        self.assertTrue(s["positive"].startswith("a yellow box, seamlessly integrated"))
        self.assertIn("lighting from the right", s["positive"])
        self.assertIn("halo", s["negative"])
        self.assertEqual(s["recipe"], ["integrate", 1.0, "right", 0.4])
        self.assertEqual(s["colour_method"], "match")  # no PCT-Net on this server

    def test_integrate_cuts_out_a_pasted_rectangle_first(self):
        c = self.result["integrate"]["cut_out"]
        # its own background goes: a "Cut-out" mask shows the object only, and the mark too
        self.assertEqual(c["pasted"]["masks"], ["Cut-out"])
        self.assertEqual(c["pasted"]["cut"], [255, 0])
        self.assertEqual((c["pasted"]["centre_used"], c["pasted"]["corner_used"]), (255, 0))
        self.assertEqual(c["pasted"]["recipe"], "Pasted")
        # already a shape: nothing to cut, the mark as it was
        self.assertEqual((c["shaped"]["masks"], c["shaped"]["recipe"]), ([], None))
        self.assertEqual(c["shaped"]["corner_used"], 255)

    def test_integrate_harmonizes_with_pct_net_when_comfyui_has_it(self):
        h = self.result["integrate"]["harmonize"]
        self.assertEqual(h["full"]["inside"], [20, 100, 240])  # the harmonized crop
        self.assertEqual((h["full"]["graph"], h["full"]["method"]), (True, "pct-net"))
        # half the amount: halfway between the object (250, 220, 20) and the harmonized colour
        for got, want in zip(h["half"]["inside"], (135, 160, 130)):
            self.assertLessEqual(abs(got - want), 2, h["half"])
        f = h["failed"]  # weights missing: the colour match, and the recipe says why
        self.assertEqual(f["method"], "match")
        self.assertIn("PCT-Net weights not found", f["fallback"])
        self.assertGreater(f["inside"][2], 100)
        k = self.result["integrate"]["klein"]
        self.assertEqual(k["layer"], "Integrated object")
        self.assertNotIn("Integrated colour", k["top_level"])  # colour match 0: no colour layer
        self.assertTrue(k["prompt"].startswith(
            "Make the object in the center of the image belong to the scene"))
        self.assertEqual(k["recipe"], ["integrate", "flux-2-klein-4b-Q4_K_M.gguf", 0.0])
        self.assertEqual(self.result["integrate"]["no_selection"],
                         "ValueError: integrate needs a brush mark or a selection around the object")
        self.assertEqual(self.result["integrate"]["bad_colour"],
                         "ValueError: colour match amount must be 0..1, got 2")

    def test_klein_versions_of_the_operations(self):
        k, model = self.result["klein"], "flux-2-klein-4b-Q4_K_M.gguf"
        for name in ("generate", "remove", "replace", "mix", "face"):
            self.assertEqual(set(k[name]["models"]), {model}, name)
            self.assertEqual(k[name]["recipe"][1], model, name)
            self.assertTrue(k[name]["unchanged"], name)
        g = k["generate"]
        self.assertEqual((g["layers"], g["bounds"]), (["Generated"], [[0, 0, 300, 200]]))
        self.assertEqual(g["prompts"], ["un zorro en la nieve, watercolor"])
        self.assertEqual(g["uploads"], [[16, 16]])  # only the reference: no canvas
        # remove and replace: the crop at the Klein size, then the references; the patch stays
        # inside the crop, limited by the softened mark
        for name, layer, mask, uploads in (
                ("remove", "Removed object", "Removed area", [[1120, 944]]),
                ("replace", "Replaced object", "Replaced area", [[1120, 944], [16, 16]])):
            step = k[name]
            self.assertEqual((step["layers"], step["children"]), ([layer], [[mask]]), name)
            self.assertEqual(step["bounds"], [[68, 18, 124, 104]], name)
            self.assertEqual(step["uploads"], uploads, name)
        self.assertTrue(k["remove"]["prompts"][0].startswith("Remove the yellow square from"))
        self.assertIn("with a blue vase", k["replace"]["prompts"][0])
        self.assertNotEqual(k["remove"]["centres"], [[128, 128, 128]])  # named: no patch
        f = k["remove_fill"]
        self.assertEqual((f["layers"], f["children"]), (["Removed object"], [["Removed area"]]))
        self.assertEqual((f["bounds"], f["uploads"]), ([[68, 18, 124, 104]], [[1120, 944]]))
        self.assertEqual(f["centres"], [[128, 128, 128]])  # the mark is covered before upload
        self.assertEqual(f["prompts"], [kt.fill_instruction()])
        self.assertEqual(f["params"], {"fill": True, "instruction": kt.fill_instruction()})
        self.assertEqual(f["recipe"][0], "remove")
        lf = k["remove_fill_lora"]  # the object-remove LoRA installed: a red box, no grey patch
        self.assertEqual(lf["prompts"], [kt.REMOVE_HIGHLIGHTED])
        self.assertEqual((lf["lora"]["lora_name"], lf["lora"]["strength_model"]),
                         ("flux-2-klein-4B-object-remove.safetensors", 1.1))
        self.assertGreater(lf["reds"], 100)  # the box drawn around the mark
        self.assertNotEqual(lf["centre"], [128, 128, 128])  # the object itself still shows
        self.assertEqual(lf["params"], {"fill": True, "remover": "lora",
                                        "instruction": kt.REMOVE_HIGHLIGHTED})
        self.assertEqual(lf["layers"], ["Removed object"])
        le = k["remove_fill_erase"]  # erase-v1 installed: the mark as image 2, nothing covered
        self.assertEqual(le["prompts"], [kt.ERASE_MASKED])
        self.assertEqual((le["lora"]["lora_name"], le["lora"]["strength_model"]),
                         ("erase_v1/erase_v1_diffusers.safetensors", 1.0))
        self.assertEqual(le["uploads"], [[1120, 944], [1120, 944]])  # same size: it lines up
        self.assertNotEqual(le["centre"], [128, 128, 128])  # the photo as it is
        self.assertEqual(le["mask"], [255, 0])  # white on the mark, black around it
        self.assertEqual(le["params"], {"fill": True, "remover": "erase",
                                        "instruction": kt.ERASE_MASKED})
        self.assertEqual(le["layers"], ["Removed object"])
        self.assertEqual(le["can_erase"], [True, False, False])
        lm = k["limbs"]  # Fix limbs: the crop and its mask, MAT erases, Klein draws from the text
        self.assertEqual((lm["layers"], lm["children"]), (["Fixed limbs"], [["Fixed limbs area"]]))
        self.assertEqual((lm["bounds"], lm["uploads"]), ([[68, 18, 124, 104]], [[1120, 944]] * 2))
        self.assertEqual(lm["prompts"], [kt.limbs_instruction("both arms raised")])
        self.assertEqual(lm["params"]["instruction"], kt.limbs_instruction("both arms raised"))
        self.assertEqual((lm["mat"], lm["erased_with"]), ("MAT_Places512_G_fp16.safetensors",) * 2)
        self.assertTrue(lm["hole"].startswith("atelier_limbs_") and lm["hole"].endswith("_mask.png"))
        self.assertEqual(lm["recipe"][0], "limbs")
        self.assertEqual(k["limbs_without_text"],
                         "ValueError: fix limbs needs how the limb should be")
        self.assertEqual(k["limbs_no_selection"],
                         "ValueError: fix limbs needs a brush mark or a selection on the limb")
        w = k["remove_fill_with"]  # what goes there, named instead of what is removed
        self.assertEqual((w["prompts"], w["centres"]),
                         ([kt.fill_instruction("the green wall")], [[128, 128, 128]]))
        self.assertTrue(f["unchanged"])
        self.assertEqual(k["remove_without_text"],
                         "ValueError: remove with FLUX.2 Klein needs a description")
        m = k["mix"]
        self.assertEqual(m["layers"], ["Technique: Watercolor", "Technique: Pop Art"])
        self.assertEqual((m["graphs"], m["uploads"]), (2, [[1248, 832]]))  # one canvas upload
        self.assertTrue(all("Description of the picture: a garden" in p for p in m["prompts"]))
        self.assertEqual(m["recipe"][0], "technique_mix")
        # Intensity with Klein: the technique layers go in a group whose opacity is the strength
        self.assertEqual(k["mix_strength"], {"group": "Klein techniques", "group_type": "grouplayer",
                                             "opacity": 153, "children": ["Technique: Watercolor"],
                                             "layer_opacity": 255, "recipe_strength": 0.6})
        self.assertTrue(k["bad_strength"].startswith("ValueError: "), k["bad_strength"])
        # the keep LoRA installed: the strength is how much Klein keeps of the canvas
        self.assertEqual(k["mix_keep"], {"parent": "root", "layer_opacity": 255,
                                         "loras": [["f2k_4B_consist_20260314.safetensors", 0.4]],
                                         "recipe": [0.6, 0.4, None]})
        lora = "f2k_4B_consist_20260314.safetensors"
        self.assertEqual(k["edit_keep"], {"loras": [[lora, 0.4]], "opacity": 255, "keep": 0.4,
                                          "strength": 0.6})
        self.assertEqual(k["edit_no_keep"], {"loras": [], "opacity": 153, "keep": None,
                                             "strength": 0.6})
        self.assertEqual(k["marked_keep"], {"loras": [[lora, 0.45]], "opacity": 255,
                                            "keep": 0.45, "strength": 0.55})
        self.assertEqual(k["marked_no_keep"], {"loras": [], "opacity": 140, "keep": None,
                                               "strength": 0.55})
        self.assertTrue(k["bad_edit_strength"].startswith("ValueError: "), k["bad_edit_strength"])
        # Van Gogh: the canvas and a detail of The Starry Night, read as image 2
        p = k["mix_painting"]
        self.assertEqual(p["uploads"], [[1248, 832], p["detail_size"]])
        self.assertEqual(p["loads"], 2)
        self.assertTrue(p["prompt"].startswith("Image 2 is a detail of a painting."), p["prompt"])
        self.assertEqual(p["painting"], {
            "artist": "vincent_van_gogh", "title": "The Starry Night", "year": "1889",
            "source": "https://commons.wikimedia.org/wiki/File:Van_Gogh_-_Starry_Night_-_"
                      "Google_Art_Project.jpg"})
        # off: the words alone, as before
        n = k["mix_no_painting"]
        self.assertEqual((n["uploads"], n["loads"], n["painting"]), ([[1248, 832]], 1, None))
        self.assertTrue(n["prompt"].startswith("Repaint image 1 as "), n["prompt"])
        self.assertNotIn("Klein techniques", [n for n in k["mix"]["layers"]])
        f = k["face"]
        self.assertEqual((f["layers"], f["children"]), (["Swapped face"], [["Swapped face area"]]))
        self.assertEqual(f["uploads"], [[1248, 832], [16, 16]])
        self.assertTrue(k["bad_kind"].startswith("ValueError: unknown marked operation"))
        self.assertEqual(k["no_selection"],
                         "ValueError: modify needs a brush mark or a selection around the area")

    def test_generate_large_document_scales_down_then_up(self):
        big = self.result["big"]
        self.assertEqual((big["latent"]["width"], big["latent"]["height"]), (1536, 768))
        self.assertEqual(big["layer_bounds"], [0, 0, 2000, 1000])

    def test_remove_inpaints_upscaled_crop_and_masks_the_selection(self):
        s = self.steps["remove"]
        self.assertEqual(s["layer"], "Removed object")
        self.assertEqual(s["top_level"], ["Background", "Generated", "Removed object"])
        self.assertEqual(names(s["children"]), [("Removed area", "transparencymask")])
        self.assertEqual(s["bounds"], [28, 18, 104, 94])
        self.assertEqual([u["size"] for u in s["uploads"]], [[1024, 928], [1024, 928]])
        graph = s["graphs"][0]
        self.assertEqual(graph["inputs"]["KSampler"]["denoise"], 1.0)
        self.assertIn("INPAINT_MaskedFill", graph["types"])
        self.assertIn("clean empty background", graph["prompts"][0])
        self.assertEqual((s["mask_inside"], s["mask_outside"]), (255, 0))
        self.assert_existing_layers_untouched("remove")
        self.assert_recipe("remove")

    def test_a_job_consumes_only_the_area_it_used(self):
        c = self.result["consume"]
        # no visible mark: the selection was the area, it goes; the hidden mark stays
        self.assertEqual(c["selection"], {"mark_left": True, "selection_left": False})
        # the visible mark was the area, it goes; the selection it did not use stays
        self.assertEqual(c["mark"], {"mark_left": False, "selection_left": True})

    def test_failures_leave_nothing_half_done_and_marks_in_a_group_are_found(self):
        b = self.result["small_bugs"]
        self.assertIn("out of memory", b["details_error"])
        self.assertEqual(b["details_layers_added"], [])  # the first region's layer went too
        self.assertTrue(b["details_mark_kept"])  # to try again
        self.assertEqual(b["integrate"], {"layer": "Integrated object", "warned": True})
        self.assertEqual(b["group"], {"found": True, "area": True, "helper": True, "marks": 1})

    def test_remove_requires_a_selection(self):
        self.assertIn("selection", self.result["remove_without_selection"])

    def test_expand_grows_canvas_with_krita_and_masks_new_area(self):
        s = self.steps["expand"]
        self.assertEqual(s["canvas"], [260, 170])
        self.assertEqual(s["top_level"][-1], "Expanded area")
        self.assertEqual(names(s["children"]), [("Expanded area mask", "transparencymask")])
        self.assertEqual((s["mask_new"], s["mask_old"]), (255, 0))
        self.assertEqual(s["background_stripe"], [10, 20, 30, 255])  # old pixels kept, shifted left+20
        pad = s["graphs"][0]["inputs"]["ImagePadForOutpaint"]
        self.assertEqual((pad["left"], pad["top"], pad["right"], pad["bottom"]), (20, 0, 40, 10))
        self.assertEqual([u["size"] for u in s["uploads"]], [[200, 160]])
        self.assert_existing_layers_untouched("expand")
        self.assert_recipe("expand")

    def test_upscale_scales_document_with_krita_and_adds_layer(self):
        s = self.steps["upscale"]
        self.assertEqual(s["canvas"], [520, 340])
        self.assertEqual(s["top_level"][-1], "AI upscale")
        self.assertEqual(s["background_bounds"], [40, 0, 400, 320])  # x2 of its post-expand extent
        self.assertEqual(s["pixel"], [250, 220, 20, 255])
        self.assertEqual([u["size"] for u in s["uploads"]], [[260, 170]])
        self.assert_recipe("upscale")

    def test_upscale_uses_the_photo_model_when_installed(self):
        p = self.result["upscale_photo"]
        self.assertEqual(p["model"], "4xNomosWebPhoto_RealPLKSR.safetensors")
        self.assertEqual(p["graph"]["model_name"], "4xNomosWebPhoto_RealPLKSR.safetensors")
        self.assertEqual((p["scaled"]["width"], p["scaled"]["height"]), (240, 160))  # 4x to x2
        self.assertEqual(p["canvas"], [240, 160])

    def test_upscale_can_clean_jpeg_artifacts_first(self):
        c = self.result["upscale_clean"]
        self.assertTrue(c["params"])
        self.assertEqual(c["graph"], ["4xNomosWebPhoto_RealPLKSR.safetensors"])  # last one listed

    def test_upscale_rejects_unsupported_factor_without_touching_canvas(self):
        self.assertIn("factor", self.result["upscale_bad_factor"])
        self.assertTrue(self.result["canvas_after_bad_factor"])

    def test_an_object_sam_cannot_find_is_a_readable_error(self):
        u = self.result["add_object_uncut"]
        self.assertIn("could not cut out", u["error"])
        self.assertTrue(u["unchanged"])

    def test_add_object_failure_leaves_no_partial_group(self):
        r = self.result["add_object_rollback"]
        self.assertEqual(r["error"], "RuntimeError: refine failed")
        self.assertEqual(r["after"], r["before"])

    def test_add_object_generates_keyed_object_composes_and_refines(self):
        s = self.steps["add_object"]
        self.assertEqual(s["top_level"][-2:], ["Added object", "AI refine"])
        self.assertEqual(s["layer"], "AI refine")
        self.assertEqual(names(s["children"]), [("Refine area", "transparencymask")])
        self.assertEqual([n["name"] for n in s["group"]], REFINE_STACK)
        generation, cut, refine = s["graphs"]
        latent = generation["inputs"]["EmptyLatentImage"]
        self.assertEqual((latent["width"], latent["height"]), (832, 1216))
        self.assertIn("light coming from the right", generation["prompts"][0])
        self.assertIn("grey background", generation["prompts"][0])
        self.assertIn("SAM3_Detect", cut["types"])  # the object is cut out by SAM, not a key
        self.assertEqual(cut["prompts"], ["small ferret:8"])
        self.assertEqual(refine["inputs"]["KSampler"]["denoise"], 0.42)
        self.assertEqual(s["uploads"][0]["size"], [832, 1216])  # the generated object, for SAM
        self.assertEqual(max(s["uploads"][1]["size"]), 1024)  # the refine crop
        self.assert_existing_layers_untouched("add_object")
        self.assert_recipe("add_object")

    def test_every_operation_wrote_a_recipe(self):
        self.assertEqual(sorted(self.result["recipes"]),
                         sorted(["generate", "remove", "expand", "upscale", "add_object"]))

    def test_unsaved_document_skips_recipe_with_warning(self):
        unsaved = self.result["unsaved"]
        self.assertEqual(unsaved["warnings"], ["document_not_saved"])
        self.assertIsNone(unsaved["recipe_path"])
        self.assertEqual(unsaved["top_level"], ["Background", "Generated"])


@unittest.skipUnless(KRITA and COMFY, "set ATELIER_KRITA_IT=1 and ATELIER_COMFY_IT=1 for the real engine")
class KritaGenerateRealEngineTest(unittest.TestCase):
    def test_generate_adds_non_empty_layer(self):
        out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-real-"))
        try:
            result = run_krita_module("operations_real", out_dir)
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)
        self.assertTrue(result["ok"], result.get("error"))
        self.assertEqual(result["layer"], "Generated")
        self.assertIn("Generated", result["top_level"])
        self.assertEqual(result["opaque_pixels"], 512 * 512)
        self.assertGreater(result["distinct_colors"], 10)


@unittest.skipUnless(KRITA and COMFY, "needs ATELIER_KRITA_IT=1, ATELIER_COMFY_IT=1 and ComfyUI with "
                                      "the FLUX.2 Klein files")
class KritaEditRealEngineTest(unittest.TestCase):
    def test_klein_edit_adds_a_non_empty_layer(self):
        out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-edit-real-"))
        try:
            result = run_krita_module("edit_real", out_dir)
        finally:
            if not os.environ.get("ATELIER_KEEP_OUT"):
                shutil.rmtree(out_dir, ignore_errors=True)
        self.assertTrue(result["ok"], result.get("error"))
        self.assertEqual((result["layer"], result["recipe"]), ("Edited", "edit"))
        self.assertEqual(result["top_level"], ["Background", "Drawing", "Edited"])
        self.assertEqual(result["opaque_pixels"], 640 * 480)
        self.assertGreater(result["distinct_colors"], 10)


if __name__ == "__main__":
    unittest.main()
