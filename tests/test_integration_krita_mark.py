"""Progress bar and the per-operation "Atelier mark" layers (remove, replace, modify, add) inside
the real Krita with fake engines, directly and through the docker panel.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from krita_atelier.ui.i18n import tr
from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"
MARK_SHAPE = {"inside": 255, "bbox_only": 0}  # the painted L, not its bounding rectangle
L_BOX = [40, 40, 80, 80]
SMALL_BOX = [20, 20, 20, 20]


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaMarkAndProgressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-mark-"))
        cls.result = run_krita_module("mark_progress", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.ops, self.ui = self.result["ops"], self.result["panel"]

    def assert_mask(self, mask, name):
        self.assertEqual(mask, {"name": name, "type": "transparencymask", **MARK_SHAPE})

    # ----- S11 progress -----
    def test_operations_report_stages_and_sampler_steps(self):
        self.assertEqual(self.ops["generate_events"], [
            ["upload", 0, 3, None, None], ["generate", 1, 3, None, None], ["generate", 1, 3, 1, 3],
            ["generate", 1, 3, 2, 3], ["generate", 1, 3, 3, 3], ["layers", 2, 3, None, None]])
        stages = [e[0] for e in self.ops["add_object_events"] if e[3] is None]
        self.assertEqual(stages, ["generate", "cut", "upload", "refine", "layers"])
        steps = [(e[0], e[3]) for e in self.ops["add_object_events"] if e[3] is not None]
        self.assertEqual(steps, [("generate", 1), ("generate", 2), ("generate", 3),
                                 ("refine", 1), ("refine", 2), ("refine", 3)])
        self.assertEqual(self.ops["overall_last_step_of_refine"], 800)  # stage 4 of 5 done
        self.assertEqual([e[0] for e in self.ops["remove"]["events"] if e[3] is None],
                         ["upload", "generate", "layers"])

    def test_panel_bar_shows_stage_and_steps_during_a_job(self):
        p = self.ui["progress"]
        self.assertEqual(self.ui["idle"], {"bar_hidden": True, "label": ""})
        during = p["during"]
        self.assertFalse(during["hidden"])
        self.assertEqual(during["maximum"], 1000)
        self.assertEqual(during["value"], 467)  # (stage 1 + 12/30) of 3
        self.assertEqual(during["label"], "Generating 12/30 (step 2 of 3)")
        self.assertFalse(any(p["buttons"].values()))
        self.assertEqual(p["error"], "")

    def test_panel_bar_resets_after_done_error_and_cancel(self):
        idle = {"hidden": True, "value": 0, "maximum": 1000, "label": "", "label_hidden": True}
        self.assertEqual(self.ui["progress"]["after"], idle)
        error = dict(self.ui["after_error"])
        self.assertEqual(error.pop("error"), "ComfyUI error: boom")
        self.assertEqual(error, idle)
        cancel = dict(self.ui["after_cancel"])
        self.assertEqual(cancel.pop("error"), tr("cancelled", "en"))
        self.assertEqual(cancel, idle)

    # ----- S15 one mark per operation -----
    def test_each_operation_has_its_own_mark_layer_and_colour(self):
        m = dict(self.ops["mark_created"])
        active = m.pop("active")
        self.assertIn(active, ("Atelier mark: remove", None))  # None: headless Krita has no view
        self.assertEqual(m, {"name": "Atelier mark: remove", "top": "Atelier mark: remove",
                             "opacity": 128, "visible": True, "empty_mask": True,
                             "colors": {"remove": [230, 30, 30], "replace": [40, 110, 230],
                                        "modify": [40, 170, 90], "add": [235, 190, 30],
                                        "details": [240, 140, 20],
                                        "integrate": [150, 70, 210],
                                        "cleanup": [0, 200, 220], "smooth": [255, 90, 170],
                                        "who": [150, 230, 40], "limbs": [150, 90, 40]},
                             "names": {"remove": "Atelier mark: remove",
                                       "replace": "Atelier mark: replace",
                                       "modify": "Atelier mark: modify",
                                       "add": "Atelier mark: add",
                                       "details": "Atelier mark: details",
                                       "integrate": "Atelier mark: integrate",
                                       "cleanup": "Atelier mark: cleanup",
                                       "smooth": "Atelier mark: smooth",
                                       "who": "Atelier mark: who",
                                       "limbs": "Atelier mark: limbs"}})
        self.assertEqual(self.ops["mark_selection"], L_BOX)
        self.assertEqual(self.ops["remove_bbox"], L_BOX)

    def test_two_marks_coexist_without_interfering(self):
        c = self.ops["coexist"]
        self.assertEqual(c["layers"], ["Atelier mark: remove", "Atelier mark: replace"])
        self.assertEqual(c["remove"], {"exists": True, "visible": True, "painted": True, "bbox": L_BOX})
        self.assertEqual(c["replace"], {"exists": True, "visible": True, "painted": True,
                                        "bbox": SMALL_BOX})
        self.assertFalse(c["add"]["exists"])
        after = self.ops["coexist_after_reshow"]
        self.assertEqual(after["layers"], ["Atelier mark: replace", "Atelier mark: remove"])
        self.assertEqual(after["remove"]["bbox"], L_BOX)
        self.assertEqual(after["replace"]["bbox"], SMALL_BOX)

    def test_remove_uses_only_its_mark_and_discards_it(self):
        r = self.ops["remove"]
        self.assertEqual(r["layer"], "Removed object")
        self.assert_mask(r["mask"], "Removed area")
        self.assertTrue(r["marks_at_upload"], r["marks_at_upload"])
        for frame in r["marks_at_upload"]:  # no mark may reach the engine's image
            self.assertEqual(set(frame.values()), {False}, frame)
        self.assertFalse(r["remove_after"]["exists"])
        self.assertTrue(r["replace_after"]["exists"])  # the other operation's mark survives
        self.assertTrue(r["replace_after"]["visible"])
        self.assertEqual(self.ops["selection_fallback"], [10, 10, 30, 20])

    def test_clear_mark_removes_only_that_operation(self):
        self.assertEqual(self.ops["clear_replace"], [True, True, True])
        self.assertEqual(self.ops["clear"], [True, False, True, True, False, False, False, False,
                                            False, False])
        self.assertEqual(self.ops["clear_again"], [False] * 10)
        self.assertEqual(self.ops["marks_left"], [])

    def test_failed_job_keeps_the_mark_and_adds_nothing(self):
        f = self.ops["failure"]
        self.assertEqual(f["error"], "RuntimeError: engine failed")
        self.assertEqual(f["remove_after"], {"exists": True, "visible": True, "painted": True, "bbox": L_BOX})
        self.assertTrue(f["modify_after"]["exists"])
        self.assertTrue(f["layers_unchanged"])

    def test_add_mark_defines_placement_instead_of_the_selection(self):
        a = self.ops["add_mark"]
        self.assertEqual(a["bbox"], [60, 90, 40, 50])
        self.assertEqual(a["placement"], [80, 140, 50])  # feet at the bottom centre, height of the paint

    def test_mask_modes_add_erase_and_soften(self):
        # Krita left in eraser mode: Add and Soften leave it, Erase takes it; Soften takes a
        # blur brush after the plain one
        e = self.ops["eraser_fake_view"]
        result = lambda mode: {"tool": True, "view": True, "mode": mode}  # noqa: E731
        for mode, eraser in (("add", False), ("erase", True)):
            self.assertEqual((e[mode]["eraser_mode"], e[mode]["presets"], e[mode]["result"]),
                             (eraser, ["BASIC"], result(mode)))
        self.assertEqual(e["soften"]["presets"], ["BASIC", "BLUR"])
        self.assertEqual((e["soften"]["eraser_mode"], e["soften"]["result"]), (False, result("soften")))
        self.assertEqual(e["add"]["tools"], ["KritaShape/KisToolBrush"])

    def test_mask_line_and_polygon_take_krita_s_own_tools(self):
        # Line: Krita's polyline in the mask's colour and plain brush (click, click, double-click
        # ends); Polygon: the polygonal selection tool, the polygon then painted into the mask
        e = self.ops["eraser_fake_view"]
        self.assertEqual(e["line"]["tools"], ["KisToolPolyline"])
        self.assertEqual((e["line"]["eraser_mode"], e["line"]["presets"]), (False, ["BASIC"]))
        # no brush preset for the polygon: Krita takes the brush back when a preset is chosen
        # while a selection tool is active (the polygonal selection never showed)
        self.assertEqual((e["polygon"]["tools"], e["polygon"]["presets"]),
                         (["KisToolSelectPolygonal"], []))
        self.assertEqual(e["polygon"]["calls"][-1], "trigger:KisToolSelectPolygonal")
        self.assertFalse(e["polygon"]["eraser_mode"])

    def test_every_read_of_the_photo_leaves_out_every_helper(self):
        h = self.ops["helpers_hidden"]
        for name, value in h["reads"].items():
            self.assertEqual(value, [200, 30, 30], name)  # the photo only
        shown = h["shown_after"]
        # shown again after the job, its own consumed mark excepted
        self.assertEqual({k: shown[k] for k in ("Atelier face 1 masks", "Atelier preview",
                                                "Atelier points")},
                         {"Atelier face 1 masks": True, "Atelier preview": True,
                          "Atelier points": True})
        self.assertFalse(shown["Atelier mark: remove"])

    def test_a_polygon_selection_is_painted_into_the_mask(self):
        f = self.ops["fill_selection"]
        self.assertEqual((f["empty"], f["painted"]), (False, True))
        self.assertEqual(f["inside"], [0, 0, 255, 255])  # BGRA: red, opaque
        self.assertEqual(f["outside"][3], 0)
        self.assertEqual(f["kept"], [0, 0, 255, 255])
        self.assertFalse(f["selection_after"])  # deselected, not an empty live selection
        self.assertEqual((f["erased"], f["taken_away"]), (True, 0))  # Polygon − takes it away

    def test_brush_uses_the_operation_colour(self):
        brush = self.ops["brush"]
        self.assertEqual(set(brush), {"tool", "view", "mode"})
        if brush["tool"]:
            self.assertIn(self.ops["brush_action_checked"], (True, False))
        self.assertEqual(self.ops["brush_api"], {"setBrushSize": True, "setForeGroundColor": True,
                                                 "fromQColor": True})
        fake = dict(self.ops["brush_fake_view"])
        model, (blue, green, red, alpha) = fake.pop("color")  # BGRA; values depend on the profile
        self.assertEqual((model, alpha), ("RGBA", 255))
        self.assertTrue(green > red and green > blue and green > 80, (blue, green, red))  # "modify" green
        self.assertEqual(fake, {"result": {"tool": True, "view": True, "mode": "add"}, "action": "KritaShape/KisToolBrush",
                                "triggered": True, "size": 8.0,  # 4 % of the 160 px short side
                                "preset": "BASIC-1", "blend": "normal", "opacity": 1.0})

    def test_the_phase_1_single_mark_becomes_the_operation_mark(self):
        legacy = self.ops["legacy"]
        self.assertEqual(legacy["name"], "Atelier mark: add")
        self.assertTrue(legacy["painted"])  # the painted content is kept
        self.assertNotIn("Atelier mark", legacy["layers"])

    def test_a_soft_mark_edge_stays_soft_in_the_selection(self):
        g = self.ops["mark_graded"]
        self.assertEqual(g["values"][0], 0)
        self.assertTrue(100 < g["values"][1] < 160)  # half way along the ramp: graded
        self.assertEqual(g["values"][2], 255)
        self.assertEqual(g["bbox"], [21, 0, 79, 40])  # the faint edge still counts as painted

    def test_objects_marks_have_the_mask_panel(self):
        p = self.ui["mark_panels"]
        # every mark, Enhance details and Fix limbs included, has the same mask panel
        self.assertEqual(p["ops"], ["add", "cleanup", "details", "integrate", "limbs", "modify",
                                    "remove", "replace", "smooth"])
        self.assertEqual(p["add"], ["Mark with brush"] * 9)
        self.assertTrue(p["same_button"])  # Mark with brush is the panel's Add
        e = self.ui["mark_erase"]
        self.assertEqual((e["args"], e["error"]), (["modify", "erase"], ""))
        self.assertEqual(e["result"], tr("mask_erasing", "en", part=tr("tab_modify", "en")))
        r = self.ui["mark_refine"]
        self.assertEqual((r["grew"], r["error"]), (True, ""))
        self.assertEqual(r["result"], tr("refine_done", "en", part=tr("tab_modify", "en")))

    def test_panel_has_mark_and_clear_buttons_in_every_section(self):
        b = self.ui["mark_buttons"]
        self.assertEqual(b["remove"], ["Mark with brush"] * 9)
        self.assertEqual(b["clear"], ["Clear mark"] * 9)
        self.assertEqual(b["aliases"], [True, True])  # the old attributes point at the remove mark

    def test_the_add_mark_without_a_view_says_where_to_paint(self):
        self.assertEqual(self.ui["add_mark_message"],
                         tr("mark_ready_place", "en", colour=tr("colour.yellow", "en")))

    def test_mark_button_creates_and_activates_the_mark(self):
        b = self.ui["mark_button"]
        self.assertEqual((b["top"], b["error"]), ("Atelier mark: remove", ""))
        self.assertIn(b["active"], ("Atelier mark: remove", None))  # None: headless Krita has no view
        self.assertEqual(b["result"], tr("mark_ready", "en", colour=tr("colour.red", "en")))
        self.assertEqual(b["names"], ["Atelier mark: remove"])

    def test_panel_jobs_use_their_own_mark_shape(self):
        for key, name in (("remove_with_mark", "Removed area"), ("replace_with_mark", "Replaced area"),
                          ("modify_with_mark", "Modified area mask")):
            self.assertEqual(self.ui[key]["error"], "", key)
            self.assert_mask(self.ui[key]["mask"], name)
        self.assertEqual(self.ui["two_marks"]["remove_bbox"], L_BOX)
        self.assertEqual(self.ui["two_marks"]["replace_bbox"], SMALL_BOX)
        self.assertFalse(self.ui["remove_with_mark"]["remove_after"]["exists"])
        self.assertTrue(self.ui["remove_with_mark"]["replace_after"]["exists"])
        self.assertFalse(self.ui["replace_with_mark"]["replace_after"]["exists"])
        self.assertFalse(self.ui["modify_with_mark"]["modify_after"]["exists"])
        self.assertEqual(self.ui["ui_mark_kept"], SMALL_BOX)  # the other mark keeps its paint
        self.assertEqual(self.ui["replace_with_mark"]["job"], tr("job_done", "en", job=tr("replace", "en")))

    def test_add_object_uses_the_yellow_mark(self):
        a = self.ui["add_with_mark"]
        self.assertEqual(a["error"], "")
        self.assertEqual(a["call"], {"feet_x": 80, "feet_y": 140, "height": 50, "light_from": "right"})
        self.assertFalse(a["add_after"]["exists"])  # discarded after the successful job

    def test_no_mark_and_no_selection_shows_message_without_engine_call(self):
        n = self.ui["no_mask"]
        self.assertEqual(n["messages"], self.ui["expected_no_mask"])
        self.assertEqual(n["graphs"], 0)
        self.assertTrue(n["unchanged"])
        self.assertTrue(n["bar_hidden"])

    # ----- S13 replace / S14 modify -----
    def test_replace_removes_the_marked_object_then_adds_the_new_one(self):
        # filling the mark with the new object's prompt often painted background only: the old
        # object is removed like Remove does, then the new one is added like Add object does
        r = self.ops["replace"]
        self.assertEqual(r["layer"], "Replaced object")
        self.assert_mask(r["mask"], "Replaced area")
        removal, generated, cut, refine = r["jobs"]
        self.assertEqual((removal["denoise"], removal["masked_fill"], removal["object"]),
                         (1.0, True, False))
        self.assertTrue(removal["prompt"].startswith("clean empty background"), removal["prompt"])
        self.assertTrue(generated["object"])
        self.assertTrue(generated["prompt"].startswith("a blue ceramic vase"), generated["prompt"])
        self.assertIn("grey background", generated["prompt"])
        self.assertEqual(cut["prompt"], "blue ceramic vase:8")  # SAM cuts the new object out
        self.assertEqual(refine["denoise"], 0.42)
        self.assertIn("Added object", r["layers"])
        self.assertEqual(r["operation"], "replace")
        self.assertFalse(r["replace_after"]["exists"])

    def test_a_replace_whose_new_object_fails_leaves_nothing_behind(self):
        f = self.ops["replace_failed"]
        self.assertIn("object generation failed", f["error"])
        self.assertTrue(f["layers_unchanged"])  # the removal is undone too
        self.assertTrue(f["replace_after"]["exists"])  # the mark is kept for another try
        self.assertTrue(f["replace_after"]["visible"])
        self.assertIn("prompt", self.ops["replace_empty_prompt"])

    def test_modify_keeps_content_with_strength_as_denoise(self):
        m = self.ops["modify"]
        self.assertEqual(m["layer"], "Modified area")
        self.assert_mask(m["mask"], "Modified area mask")
        self.assertEqual(m["denoise"], 0.4)
        self.assertFalse(m["masked_fill"])
        self.assertTrue(m["prompt"].startswith("make it golden"))
        self.assertFalse(m["modify_after"]["exists"])
        self.assertIn("strength", self.ops["modify_bad_strength"])

    def test_an_improved_modifier_text_is_used_verbatim(self):
        for key, positive in (("replace_enhanced", "CUSTOM POSITIVE vase"),
                              ("modify_enhanced", "CUSTOM POSITIVE golden")):
            self.assertTrue(self.ops[key]["prompt"].startswith(positive), key)
            self.assertEqual(self.ops[key]["positive"], positive, key)

    def test_recipes_record_replace_and_modify(self):
        self.assertEqual(self.ops["recipe_prompts"], {"replace": "a blue ceramic vase",
                                                      "modify": "make it golden"})
        self.assertEqual(self.ops["recipes"]["modify"]["strength"], 0.4)
        replace = self.ops["recipes"]["replace"]  # both steps: the removal, then the new object
        self.assertEqual((replace["removal"]["denoise"], replace["refine_denoise"]), (1.0, 0.42))
        self.assertEqual(self.ui["recipes"], {
            "remove": {"prompt": "", "strength": None, "denoise": 1.0, "refine": None},
            "replace": {"prompt": "a blue ceramic vase", "strength": None, "denoise": 1.0,
                        "refine": 0.42},
            "modify": {"prompt": "make it golden", "strength": 0.4, "denoise": 0.4, "refine": None}})

    def test_panel_input_messages_and_spanish_labels(self):
        self.assertEqual(self.ui["replace_empty"], tr("error_empty_replace", "en"))
        self.assertEqual(self.ui["modify_with_mark"]["strength_range"], [0.2, 0.9])
        self.assertEqual(self.ui["spanish"], ["Marcar con pincel", "Borrar marca", "Reemplazar", "Modificar"])


if __name__ == "__main__":
    unittest.main()
