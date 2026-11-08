"""Progress bar, "Mark with brush", and remove / replace / modify from the mark, inside the real
Krita with fake engines (operations directly and through the docker panel).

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
        self.assertEqual(stages, ["generate", "upload", "refine", "layers"])
        steps = [(e[0], e[3]) for e in self.ops["add_object_events"] if e[3] is not None]
        self.assertEqual(steps, [("generate", 1), ("generate", 2), ("generate", 3),
                                 ("refine", 1), ("refine", 2), ("refine", 3)])
        self.assertEqual(self.ops["overall_last_step_of_refine"], 750)  # stage 3 of 4 done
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

    # ----- S12 mark -----
    def test_mark_layer_is_created_on_top_active_and_semi_transparent(self):
        m = self.ops["mark_created"]
        active = m.pop("active")
        self.assertIn(active, ("Atelier mark", None))  # None: headless Krita has no view to activate in
        self.assertEqual(m, {"top": "Atelier mark", "opacity": 128, "visible": True, "empty_mask": True})
        self.assertEqual(self.ops["mark_selection"], [40, 40, 80, 80])
        r = self.ops["mark_fresh"]  # after a successful job the next mark starts from scratch
        self.assertEqual(r, {"count": 1, "top": "Atelier mark", "visible": True, "painted": False})

    def test_mark_button_creates_and_activates_the_mark(self):
        b = self.ui["mark_button"]
        self.assertEqual((b["top"], b["opacity"], b["error"]), ("Atelier mark", 128, ""))
        self.assertIn(b["active"], ("Atelier mark", None))  # None: headless Krita has no view
        self.assertEqual(b["result"], tr("mark_ready", "en"))

    def test_brush_tool_switch_reports_what_headless_krita_allows(self):
        brush = self.ops["brush"]
        self.assertEqual(set(brush), {"tool", "view"})
        if brush["tool"]:
            self.assertIn(self.ops["brush_action_checked"], (True, False))
        self.assertEqual(self.ops["brush_api"], {"setBrushSize": True, "setForeGroundColor": True,
                                                 "fromQColor": True})
        fake = dict(self.ops["brush_fake_view"])
        model, (blue, green, red, alpha) = fake.pop("color")  # BGRA; values depend on the profile
        self.assertEqual((model, alpha), ("RGBA", 255))
        self.assertTrue(red > 150 and green < 60 and blue < 60, (blue, green, red))
        self.assertEqual(fake, {"result": {"tool": True, "view": True}, "action": "KritaShape/KisToolBrush",
                                "triggered": True, "size": 8.0})  # 4 % of the 160 px short side, at least 8

    def test_remove_uses_the_painted_mark_and_discards_it(self):
        r = self.ops["remove"]
        self.assertEqual(r["layer"], "Removed object")
        self.assert_mask(r["mask"], "Removed area")
        self.assertEqual(r["mark_visible_at_upload"], [False, False])  # never in the engine's image
        self.assertTrue(r["mark_gone_after"])
        self.assertTrue(r["unchanged"])
        self.assertTrue(self.ops["hidden_mark_not_used"])
        self.assertEqual(self.ops["selection_fallback"], [10, 10, 30, 20])

    def test_failed_job_shows_the_mark_again_and_adds_nothing(self):
        f = self.ops["failure"]
        self.assertEqual(f["error"], "RuntimeError: engine failed")
        self.assertTrue(f["mark_visible"])
        self.assertTrue(f["mark_still_painted"])  # kept to retry
        self.assertTrue(f["layers_unchanged"])

    def test_clear_mark_removes_the_layer(self):
        self.assertEqual(self.ops["clear"], [True, True, False])
        self.assertEqual(self.ui["clear"], {"gone": True, "result": tr("mark_cleared", "en")})
        self.assertEqual(self.ui["clear_again"], tr("mark_none", "en"))

    def test_no_mark_and_no_selection_shows_message_without_engine_call(self):
        n = self.ui["no_mask"]
        self.assertEqual(n["messages"], self.ui["expected_no_mask"])
        self.assertEqual(n["graphs"], 0)
        self.assertTrue(n["unchanged"])
        self.assertTrue(n["bar_hidden"])

    def test_panel_jobs_use_the_mark_shape(self):
        for key, name in (("remove_with_mark", "Removed area"), ("replace_with_mark", "Replaced area"),
                          ("modify_with_mark", "Modified area mask")):
            self.assertEqual(self.ui[key]["error"], "", key)
            self.assert_mask(self.ui[key]["mask"], name)
            self.assertTrue(self.ui[key]["mark_gone"], key)
        self.assertTrue(self.ui["ui_mark_fresh"])  # marking again after a job starts empty
        self.assertTrue(self.ui["remove_with_mark"]["unchanged"])
        self.assertEqual(self.ui["replace_with_mark"]["job"], tr("job_done", "en", job=tr("replace", "en")))

    # ----- S13 replace / S14 modify -----
    def test_replace_fills_the_mark_with_the_new_object(self):
        r = self.ops["replace"]
        self.assertEqual(r["layer"], "Replaced object")
        self.assert_mask(r["mask"], "Replaced area")
        self.assertEqual(r["denoise"], 1.0)
        self.assertTrue(r["masked_fill"])
        self.assertTrue(r["prompt"].startswith("a blue ceramic vase"))
        self.assertTrue(r["mark_gone_after"])
        self.assertTrue(r["unchanged"])
        self.assertIn("prompt", self.ops["replace_empty_prompt"])

    def test_modify_keeps_content_with_strength_as_denoise(self):
        m = self.ops["modify"]
        self.assertEqual(m["layer"], "Modified area")
        self.assert_mask(m["mask"], "Modified area mask")
        self.assertEqual(m["denoise"], 0.4)
        self.assertFalse(m["masked_fill"])
        self.assertTrue(m["prompt"].startswith("make it golden"))
        self.assertTrue(m["unchanged"])
        self.assertIn("strength", self.ops["modify_bad_strength"])

    def test_recipes_record_replace_and_modify(self):
        self.assertEqual(self.ops["recipe_prompts"], {"replace": "a blue ceramic vase", "modify": "make it golden"})
        self.assertEqual(self.ops["recipes"]["modify"]["strength"], 0.4)
        self.assertEqual(self.ops["recipes"]["replace"]["denoise"], 1.0)
        self.assertEqual(self.ui["recipes"], {
            "remove": {"prompt": "", "strength": None, "denoise": 1.0},
            "replace": {"prompt": "a blue ceramic vase", "strength": None, "denoise": 1.0},
            "modify": {"prompt": "make it golden", "strength": 0.4, "denoise": 0.4}})

    def test_panel_input_messages_and_spanish_labels(self):
        self.assertEqual(self.ui["replace_empty"], tr("error_empty_replace", "en"))
        self.assertEqual(self.ui["modify_with_mark"]["strength_range"], [0.2, 0.9])
        self.assertEqual(self.ui["spanish"], ["Marcar con pincel", "Borrar marca", "Reemplazar", "Modificar"])


if __name__ == "__main__":
    unittest.main()
