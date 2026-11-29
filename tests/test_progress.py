"""Progress across the stages of an operation, the engine port forwarding it, and its UI strings."""
import unittest

from krita_atelier.operations import jobs, progress
from krita_atelier.ui import i18n


class StagesTest(unittest.TestCase):
    def test_stage_start_and_steps_carry_index_and_count(self):
        events = []
        stages = progress.Stages(events.append, ("upload", "generate", "layers"))
        stages.start("upload")
        step = stages.start("generate")
        step(12, 30)
        stages.start("layers")
        self.assertEqual([(e.stage, e.index, e.count, e.value, e.maximum) for e in events],
                         [("upload", 0, 3, None, None), ("generate", 1, 3, None, None),
                          ("generate", 1, 3, 12, 30), ("layers", 2, 3, None, None)])

    def test_overall_advance_is_stage_plus_step_fraction(self):
        e = progress.ProgressEvent("generate", 1, 4, 15, 30)
        self.assertEqual(e.overall(1000), 375)  # (1 + 0.5) / 4
        self.assertEqual(progress.ProgressEvent("upload", 0, 4).overall(1000), 0)
        self.assertEqual(progress.ProgressEvent("refine", 2, 4, 30, 30).overall(1000), 750)
        self.assertEqual(progress.ProgressEvent("layers", 3, 4, 99, 30).overall(1000), 1000)  # clamped
        self.assertTrue(e.determinate)
        self.assertFalse(progress.ProgressEvent("upload", 0, 4).determinate)

    def test_step_callback_keeps_its_stage_when_called_late(self):
        events = []
        stages = progress.Stages(events.append, ("generate", "refine"))
        first = stages.start("generate")
        stages.start("refine")
        first(30, 30)  # a late step of the first stage
        self.assertEqual((events[-1].stage, events[-1].index), ("generate", 0))

    def test_without_callback_nothing_is_reported(self):
        stages = progress.Stages(None, ("generate",))
        self.assertIsNone(stages.start("generate"))

    def test_unknown_stage_raises(self):
        with self.assertRaises(ValueError):
            progress.Stages(lambda e: None, ("generate",)).start("refine")


class EnginePortTest(unittest.TestCase):
    class Engine:
        def __init__(self):
            self.kwargs = []

        def run(self, graph, timeout=600, **kwargs):
            self.kwargs.append(kwargs)
            if "progress" in kwargs:
                kwargs["progress"](1, 2)
            return [{"filename": "a.png"}]

        def download(self, image):
            return b"png"

    def test_progress_is_passed_only_when_given(self):
        engine, seen = self.Engine(), []
        jobs.run_single(engine, {}, timeout=1)
        jobs.run_single(engine, {}, timeout=1, progress=lambda v, m: seen.append((v, m)))
        self.assertEqual(engine.kwargs[0], {})
        self.assertEqual(seen, [(1, 2)])


class MarkAndModifyPlanTest(unittest.TestCase):
    def test_strength_inside_range_is_kept(self):
        from krita_atelier.operations import plan
        self.assertEqual(plan.DEFAULT_MODIFY_STRENGTH, 0.55)
        self.assertEqual(plan.check_strength(0.2), 0.2)
        self.assertEqual(plan.check_strength(0.9000001), 0.9)

    def test_strength_outside_range_raises(self):
        from krita_atelier.operations import plan
        for value in (0.1, 0.95, 1.0):
            with self.assertRaises(ValueError, msg=value):
                plan.check_strength(value)

    def test_brush_size_follows_the_short_side(self):
        from krita_atelier.operations import plan
        self.assertEqual(plan.mark_brush_size(2000, 1000), 40)
        self.assertEqual(plan.mark_brush_size(64, 48), 8)


class ProgressStringsTest(unittest.TestCase):
    KEYS = ["stage.upload", "stage.generate", "stage.refine", "stage.upscale", "stage.layers",
            "stage_steps", "stage_line", "mark_brush", "clear_mark", "replace", "replace_prompt",
            "modify", "modify_prompt", "modify_strength", "error_empty_replace", "error_empty_modify",
            "error_no_mask_replace", "error_no_mask_modify", "mark_ready", "mark_ready_brush",
            "mark_ready_add", "mark_tooltip", "mark_add_tooltip", "llm_toggle",
            "llm_tooltip", "enhancing", "improve", "improving", "enhanced_with", "llm_ready", "llm_down",
            "llm_missing", "llm_unknown", "translation_title", "translation_original", "translation_text", "use_translation", "edit_translation", "llm_starting", "llm_start_failed", "start_llm",
            "notice_llm_fallback",
            "estimate", "finish", "subject", "find_subject", "colour", "apply_colour",
            "apply_finishing", "mix", "interview", "analyze_references", "apply_answers", "show_examples", "examples_done", "mix_regions",
            "interview_ready", "interview_analyzed", "error_no_references", "error_no_subject", "error_no_techniques",
            "mark_cleared", "mark_none"]

    def test_every_new_key_exists_in_english_and_spanish(self):
        for language in ("en", "es"):
            missing = [k for k in self.KEYS if k not in i18n.STRINGS[language]]
            self.assertEqual(missing, [], language)

    def test_stage_line_formats_steps_and_stage_number(self):
        self.assertEqual(i18n.tr("stage_line", "en", stage="Generating 12/30", index=2, count=3),
                         "Generating 12/30 (step 2 of 3)")
        self.assertEqual(i18n.tr("stage_steps", "es", stage=i18n.tr("stage.refine", "es"), value=5, maximum=30),
                         "Refinando 5/30")


if __name__ == "__main__":
    unittest.main()
