"""Pure parts of the docker panel: i18n lookup and fallback, payload building, seed parsing,
readable messages for results and errors (no Krita or PyQt5 needed)."""
import unittest
from pathlib import Path

from krita_atelier.comfyui.client import ComfyError
from krita_atelier.operations.jobs import ReferenceSpec
from krita_atelier.prompting.enhancer import TECHNIQUES
from krita_atelier.ui import i18n, payload


class LanguageTest(unittest.TestCase):
    def test_spanish_locales_pick_spanish(self):
        for name in ("es", "es_AR", "es-ES", "ES_mx"):
            self.assertEqual(i18n.pick_language(name), "es", name)

    def test_other_or_missing_locales_fall_back_to_english(self):
        for name in ("en_US", "fr_FR", "", None, "C"):
            self.assertEqual(i18n.pick_language(name), "en", name)

    def test_every_key_has_english_and_spanish(self):
        self.assertEqual(set(i18n.STRINGS["en"]), set(i18n.STRINGS["es"]))

    def test_tr_formats_and_falls_back(self):
        self.assertEqual(i18n.tr("generate", "es"), "Generar")
        self.assertEqual(i18n.tr("generate", "fr"), "Generate")
        self.assertIn("Generated", i18n.tr("result_layer", "en", layer="Generated"))
        self.assertEqual(i18n.tr("no_such_key", "es"), "no_such_key")

    def test_spanish_strings_differ_from_english(self):
        self.assertNotEqual(i18n.tr("notice_not_english", "es"), i18n.tr("notice_not_english", "en"))


class SeedTest(unittest.TestCase):
    def test_empty_means_random(self):
        self.assertIsNone(payload.parse_seed(""))
        self.assertIsNone(payload.parse_seed("   "))

    def test_number_is_kept(self):
        self.assertEqual(payload.parse_seed(" 42 "), 42)
        self.assertEqual(payload.parse_seed("0"), 0)

    def test_invalid_seed_raises(self):
        for text in ("abc", "-1", "1.5", str(2 ** 31)):
            with self.assertRaises(ValueError, msg=text):
                payload.parse_seed(text)


class TechniqueTest(unittest.TestCase):
    def test_rows_list_every_technique_with_its_painter(self):
        rows = payload.technique_rows("en")
        self.assertEqual([key for key, _ in rows], list(TECHNIQUES))
        labels = dict(rows)
        self.assertEqual(labels["chiaroscuro"], "Chiaroscuro (Caravaggio)")
        self.assertIn("Vincent van Gogh", labels["oil_impasto"])

    def test_rows_are_localized(self):
        self.assertEqual(dict(payload.technique_rows("es"))["watercolor"], "Acuarela (J. M. W. Turner)")

    def test_only_checked_techniques_with_rounded_weights(self):
        rows = [("oil_impasto", True, 0.7000000001), ("watercolor", False, 1.0), ("sfumato", True, 1.0)]
        self.assertEqual(payload.selected_techniques(rows), [("oil_impasto", 0.7), ("sfumato", 1.0)])

    def test_weight_out_of_range_raises(self):
        for weight in (0.05, 2.5):
            with self.assertRaises(ValueError):
                payload.selected_techniques([("oil_impasto", True, weight)])


class ReferenceTest(unittest.TestCase):
    def test_payload_keeps_order_paths_and_weights(self):
        rows = [("/a/face.png", 0.6), ("/b/style.jpg", 0.35000001)]
        self.assertEqual(payload.reference_payload(rows), [("/a/face.png", 0.6), ("/b/style.jpg", 0.35)])

    def test_default_weight_is_the_operations_default(self):
        self.assertEqual(payload.DEFAULT_REFERENCE_WEIGHT, 0.6)

    def test_negative_weight_raises(self):
        with self.assertRaises(ValueError):
            payload.reference_payload([("/a.png", -0.1)])

    def test_a_general_row_without_region_stays_a_plain_pair(self):
        self.assertEqual(payload.reference_payload([("/a.png", 0.6, "general", None)]),
                         [("/a.png", 0.6)])

    def test_a_role_or_a_region_gives_a_reference_spec(self):
        region = object()
        self.assertEqual(
            payload.reference_payload([("/s.png", 0.80000001, "style", None),
                                       ("/g.png", 0.5, "general", region)]),
            [ReferenceSpec("/s.png", 0.8, "style"), ReferenceSpec("/g.png", 0.5, "general", region)])

    def test_dropped_images_keep_existing_image_files_in_order(self):
        import tempfile
        folder = Path(tempfile.mkdtemp(prefix="atelier-drop-"))
        try:
            files = {}
            for name in ("b.JPG", "a.png", "notes.txt", "c.webp"):
                files[name] = folder / name
                files[name].write_bytes(b"x")
            (folder / "dir.png").mkdir()
            dropped = [str(files["b.JPG"]), str(files["notes.txt"]), str(folder / "missing.png"),
                       str(folder / "dir.png"), str(files["a.png"]), str(files["a.png"]),
                       str(files["c.webp"])]
            self.assertEqual(payload.dropped_images(dropped),
                             [str(files["b.JPG"]), str(files["a.png"]), str(files["c.webp"])])
            self.assertEqual(payload.dropped_images([]), [])
        finally:
            import shutil
            shutil.rmtree(folder)

    def test_the_image_filter_lists_every_accepted_extension(self):
        self.assertEqual(payload.IMAGE_FILTER, "Images (*.png *.jpg *.jpeg *.webp *.bmp)")

    def test_roles_offered_in_the_references_tab(self):
        self.assertEqual(payload.REFERENCE_ROLES,
                         ("general", "style", "composition", "structure", "palette"))
        self.assertEqual(payload.REGION_ROLES, ("general", "style", "composition"))


class MessageTest(unittest.TestCase):
    def test_result_lines_with_recipe(self):
        lines = payload.result_lines("Generated", Path("/w/doc.atelier/x-generate.json"), [], "en")
        self.assertEqual(len(lines), 2)
        self.assertIn("Generated", lines[0])
        self.assertIn("/w/doc.atelier/x-generate.json", lines[1])

    def test_result_lines_warn_when_document_not_saved(self):
        lines = payload.result_lines("Generated", None, ["document_not_saved"], "es")
        self.assertIn(i18n.tr("warning_document_not_saved", "es"), lines)
        self.assertFalse(any("None" in line for line in lines))

    def test_result_lines_include_non_english_notice(self):
        lines = payload.result_lines("Generated", None, ["prompt_not_english", "document_not_saved"], "en")
        self.assertIn(i18n.tr("notice_not_english", "en"), lines)

    def test_common_engine_failures_say_what_to_do(self):
        cases = {
            "ComfyUI job failed: Allocation on device 0 would exceed allowed memory. (out of memory)":
                "error_gpu_memory",
            "ComfyUI not reachable at http://127.0.0.1:8188: [Errno 111] Connection refused":
                "error_comfy_unreachable",
            "ComfyUI job was interrupted": "error_comfy_interrupted",
            "ComfyUI rejected /prompt: Value not in list: ckpt_name: 'x.safetensors' not in []":
                "error_comfy_missing_model",
            "ComfyUI job abc did not finish within 600s": "error_comfy_timeout",
        }
        for detail, key in cases.items():
            for lang in ("en", "es"):
                self.assertEqual(payload.error_message(ComfyError(detail), lang), i18n.tr(key, lang),
                                 detail)
        self.assertIn("Krita AI Diffusion", i18n.tr("error_gpu_memory", "es"))

    def test_error_messages_are_readable(self):
        self.assertEqual(payload.error_message(ComfyError("ComfyUI job failed: boom"), "en"),
                         "ComfyUI error: ComfyUI job failed: boom")  # not a known failure: as is
        self.assertEqual(payload.error_message(ValueError("prompt is empty"), "es"),
                         "Datos no válidos: prompt is empty")
        message = payload.error_message(KeyError("boom"), "en")
        self.assertIn("KeyError", message)
        self.assertNotIn("Traceback", message)


class SummaryTest(unittest.TestCase):
    def test_the_summary_names_the_recipe_and_the_estimate(self):
        text = payload.summary("painting", [("oil_impasto", 0.7), ("watercolor", 0.3)], 2,
                               "bw", ["focus", "grain"], "en")
        self.assertIn("Style: Painting", text)
        self.assertIn("Techniques: oil_impasto 0.7, watercolor 0.3", text)
        self.assertIn("References: 2", text)
        self.assertIn("Colour: Black and white", text)
        self.assertIn("Finishing: Focus, Grain", text)
        self.assertIn(payload.estimate_text(30, 2, "en"), text)

    def test_a_plain_job_says_so_in_spanish(self):
        text = payload.summary("photo", [], 0, "full", [], "es")
        self.assertIn("Estilo: Foto", text)
        self.assertNotIn("Técnicas", text)
        self.assertIn("Referencias: 0", text)
        self.assertIn("Color: Color completo", text)


if __name__ == "__main__":
    unittest.main()


class SpanishFormTest(unittest.TestCase):
    def test_the_spanish_panel_addresses_the_user_as_usted(self):
        from krita_atelier.ui.i18n import tr
        self.assertEqual(tr("translation_title", "es"), "Revise el texto preparado")


class SectionNameTest(unittest.TestCase):
    def test_a_section_is_not_named_like_its_tab(self):
        # Landscape > Clean up the scene holds Remove clutter and Smooth artifacts
        from krita_atelier.ui.i18n import tr
        self.assertEqual(tr("cleanup_title", "en"), "Remove clutter")
        self.assertEqual(tr("cleanup_title", "es"), "Quitar estorbos")


class AreaSourceTest(unittest.TestCase):
    """The line under each marked tab: which area the operation will use."""

    def test_the_mark_wins_and_says_so_when_a_selection_is_also_active(self):
        self.assertEqual(payload.area_source(True, False), "area.mark")
        self.assertEqual(payload.area_source(True, True), "area.mark_over_selection")

    def test_without_a_mark_the_active_selection_is_used(self):
        self.assertEqual(payload.area_source(False, True), "area.selection")

    def test_nothing_marked_or_selected(self):
        self.assertEqual(payload.area_source(False, False), "area.none")
        self.assertEqual(payload.area_source(False, False, canvas_fallback=True), "area.canvas")

    def test_every_line_is_translated(self):
        for key in ("area.mark", "area.mark_over_selection", "area.selection", "area.none",
                    "area.canvas"):
            for language in ("en", "es"):
                self.assertNotEqual(i18n.tr(key, language), key, (key, language))


class NamesPhraseTest(unittest.TestCase):
    """What Detect picked, as the text of Remove's "What to remove" (Klein needs it named)."""

    def test_names_join_in_order_without_repeats(self):
        self.assertEqual(payload.names_phrase(["clock"]), "the clock")
        self.assertEqual(payload.names_phrase(["clock", "dial", "clock"]), "the clock and the dial")
        self.assertEqual(payload.names_phrase(["glass", "straw", "lemon"]),
                         "the glass, the straw and the lemon")

    def test_nothing_picked_is_empty(self):
        self.assertEqual(payload.names_phrase([]), "")
