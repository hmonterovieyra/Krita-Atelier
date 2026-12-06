"""The docker panel (AtelierPanel) inside the real Krita, driven programmatically with a fake engine.

Skipped unless ATELIER_KRITA_IT=1 (needs a display, e.g. DISPLAY=:0).
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from krita_atelier.operations.plan import mark_brush_size
from krita_atelier.ui.i18n import tr
from krita_atelier.workbench import landscape as landscape_catalog
from tests.test_integration_krita import run_krita_module

KRITA = os.environ.get("ATELIER_KRITA_IT") == "1"


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaPanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-ui-"))
        cls.result = run_krita_module("ui_panel", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def setUp(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.r = self.result

    def assert_all_enabled(self, buttons):
        self.assertTrue(buttons)
        self.assertTrue(all(buttons.values()), buttons)

    def test_server_status_is_shown(self):
        self.assertEqual(self.r["server_label"], [True, tr("server_ok", "en", url="http://127.0.0.1:8188")])
        self.assertEqual(self.r["server_down_es"],
                         [True, tr("server_down", "es", url="http://127.0.0.1:8188")])

    def test_a_down_comfyui_server_can_be_started_from_the_panel(self):
        self.assertTrue(self.r["server_offline_ready"])
        self.assertEqual(self.r["server_offline"]["label"],
                         tr("server_down", "en", url="http://127.0.0.1:8188"))
        self.assertTrue(self.r["server_offline"]["visible"])
        self.assertTrue(self.r["server_started_ready"])
        self.assertEqual(self.r["server_started"]["label"],
                         tr("server_ok", "en", url="http://127.0.0.1:8188"))
        self.assertFalse(self.r["server_started"]["visible"])

    def test_settings_are_saved_applied_and_passed_to_the_job(self):
        self.assertTrue(self.r["settings_tab"])
        self.assertEqual(self.r["settings_defaults"]["steps"], 30)
        saved = self.r["settings_saved"]
        self.assertEqual(saved["file"]["steps"], 8)
        self.assertEqual(saved["file"]["cfg"], 6.5)
        self.assertIn("Settings saved to", saved["text"])
        self.assertIn("8", saved["estimate"])
        self.assertEqual(self.r["settings_job_steps"], 8)
        # recipes: on by default; turned off, saved to the file and passed to the job
        self.assertTrue(self.r["settings_recipes_default"])
        self.assertIs(self.r["settings_recipes_file"], False)
        self.assertIs(self.r["settings_recipes_job"], False)
        self.assertEqual(self.r["settings_bad_url"], tr("settings_bad_url", "en"))
        self.assertEqual(self.r["settings_url_kept"], "ftp://example.com")

    def test_a_comfyui_the_plugin_cannot_start_offers_no_start_button(self):
        self.assertTrue(self.r["server_remote_ready"])
        self.assertIn("not reachable", self.r["server_remote"]["label"])
        self.assertFalse(self.r["server_remote"]["visible"])

    def test_enhance_fills_editable_positive_and_negative(self):
        e = self.r["enhance_en"]
        self.assertTrue(e["positive"].startswith("a cat sleeping on a red sofa, photorealistic"))
        self.assertIn("blurry", e["negative"])
        self.assertTrue(e["notice_hidden"])
        self.assertTrue(e["editable"])

    def test_spanish_prompt_shows_visible_notice(self):
        s = self.r["spanish"]
        self.assertFalse(s["notice_hidden"])
        self.assertEqual(s["notice"], s["expected_notice"])
        self.assertEqual(s["generate_text"], "Generar")
        self.assertTrue(s["positive"].startswith("un gato jugando con un perro"))
        self.assertEqual(self.r["spanish_empty"], tr("error_empty_prompt", "es"))

    def test_llm_enhance_uses_the_local_model(self):
        self.assertTrue(self.r["llm_ready"])
        llm = self.r["llm"]
        self.assertEqual(llm["positive"], "LLM POSITIVE a red apple")
        self.assertEqual(llm["negative"], "LLM NEGATIVE")
        self.assertTrue(llm["notice_hidden"])
        self.assertTrue(llm["button"])
        self.assertEqual(llm["result"], tr("enhanced_with", "en", engine="llm"))
        self.assertEqual(llm["calls"], 1)

    def test_llm_failure_falls_back_with_a_notice(self):
        self.assertTrue(self.r["llm_fallback_ready"])
        f = self.r["llm_fallback"]
        self.assertTrue(f["positive"].startswith("un gato naranja"))
        self.assertEqual(f["notice"], tr("notice_llm_fallback", "en"))
        self.assertTrue(f["visible"])
        self.assertEqual(f["result"], tr("enhanced_with", "en", engine="rules"))

    def test_an_auto_translation_is_shown_and_confirmed_before_the_job(self):
        self.assertTrue(self.r["auto_translation_shown"])
        t = self.r["auto_translation"]
        self.assertIn("un jarrón azul", t["original"])
        self.assertIn("LLM POSITIVE a red apple", t["translation"])
        self.assertEqual(t["calls"], 0)  # nothing ran before the confirmation
        self.assertTrue(self.r["translation_once"]["box_hidden"])
        self.assertEqual(self.r["translation_once"]["calls"], 1)  # confirmed once, later runs go on
        self.assertTrue(self.r["rules_no_translation_box"])  # rules do not translate
        self.assertTrue(self.r["gen_translation_shown"])
        self.assertTrue(self.r["expand_translation_shown"])

    def test_a_missing_mark_is_reported_before_the_model_translates(self):
        p = self.r["prep_no_mark"]
        self.assertEqual(p["error"], tr("error_no_mask_replace", "en"))
        self.assertEqual((p["llm"], p["box_hidden"], p["buttons"]), (0, True, True))

    def test_the_progress_starts_at_the_click_and_cancel_drops_the_preparation(self):
        r = self.r["prep_running"]
        self.assertTrue(r["bar"])
        self.assertEqual(r["label"], tr("prepare.translate", "en"))
        self.assertTrue(r["cancel"])
        self.assertEqual(r["job"], tr("job_preparing", "en", job=tr("replace", "en")))
        c = self.r["prep_confirm"]
        self.assertEqual(c["label"], tr("prepare.confirm", "en"))
        self.assertEqual(c["job"], tr("job_preparing", "en", job=tr("replace", "en")))
        self.assertFalse(c["bar_busy"])  # waiting for the user is not work: no running bar
        self.assertFalse(c["notice"])  # the model translated: no "kept as written" notice
        self.assertTrue(c["below_tabs"])
        self.assertTrue(c["cancel"])
        x = self.r["prep_cancelled"]
        self.assertEqual((x["box_hidden"], x["bar_hidden"], x["buttons"], x["calls"]),
                         (True, True, True, 0))
        self.assertEqual(x["job"], tr("job_idle", "en"))

    def test_the_mark_message_names_the_operation_colour(self):
        self.assertIn(tr("colour.blue", "en"), self.r["prep_mark_replace"])

    def test_the_klein_create_prompt_and_painters_description_are_prepared(self):
        p = self.r["prepare_all"]
        c = p["klein_create"]
        self.assertEqual((c["shown"], c["original"], c["prepared"]),
                         (True, tr("translation_original", "en",
                                   text="un zorro en la nieve al amanecer"),
                          tr("translation_text", "en", text="a fox in the snow at dawn")))
        self.assertEqual((c["kinds"], c["prompt"]), (["klein"], "a fox in the snow at dawn"))
        self.assertIn("These words describe the picture to create", c["about"])
        m = p["klein_mix"]
        self.assertEqual((m["shown"], m["kinds"], m["description"]),
                         (True, ["klein"], "a woman in a red dress by a window"))
        self.assertIn("These words describe what the picture shows", m["about"])

    def test_every_free_text_is_prepared_the_same_way(self):
        p = self.r["prepare_all"]
        k = p["klein_spanish"]  # a Klein text is translated and improved in Klein's own phrasing
        self.assertTrue(k["shown"])
        self.assertEqual(k["original"], tr("translation_original", "en", text="hazlo acuarela"))
        self.assertEqual(k["prepared"], tr("translation_text", "en",
                                           text="turn it into a watercolour painting"))
        self.assertEqual(k["kinds"], ["klein"])
        self.assertEqual((k["field"], k["text"]), ("turn it into a watercolour painting",) * 2)
        c = p["concept"]  # a SAM 3 field looks for the English noun phrase
        self.assertTrue(c["shown"])
        self.assertEqual(c["kinds"], ["concept"])
        self.assertEqual((c["field"], c["text"]), ("blue shirt", "blue shirt"))
        d = p["look_details"]
        self.assertTrue(d["shown"])
        self.assertEqual(d["kinds"], ["klein"])
        self.assertIn("with a side part", d["words"])
        self.assertNotIn("con raya al costado", d["words"])

    def test_the_check_shows_whenever_the_model_changed_the_text(self):
        e = self.r["prepare_all"]["sdxl_english"]
        self.assertTrue(e["shown"])  # English too: it used to run silently
        self.assertEqual(e["original"], tr("translation_original", "en", text="a blue vase"))
        self.assertEqual(e["enhanced"], "LLM POSITIVE a red apple")

    def test_keep_my_text_runs_the_users_words_and_is_remembered(self):
        p = self.r["prepare_all"]
        self.assertEqual(p["keep_label"], tr("keep_text", "en"))
        self.assertEqual((tr("keep_text", "en"), tr("keep_text", "es")),
                         ("Keep my text", "Usar mi texto"))
        k = p["klein_keep"]
        self.assertTrue(k["shown"])
        self.assertEqual(k["prepared"], tr("translation_text", "en",
                                           text="make the whole picture deep blue"))
        self.assertEqual((k["field"], k["text"], k["asked"]), ("make it blue", "make it blue", 1))
        self.assertTrue(k["notice_hidden"])
        self.assertEqual(p["klein_keep_again"], {"box_hidden": True, "asked": 0,
                                                 "text": "make it blue"})

    def test_improve_follows_the_tabs_model(self):
        p = self.r["prepare_all"]
        self.assertEqual(p["improve_klein"], {"field": "replace it with a tall blue ceramic vase",
                                              "kinds": ["klein"]})
        self.assertEqual(p["improve_sdxl"], {"field": "LLM POSITIVE a red apple",
                                             "kinds": ["sdxl"]})

    def test_with_the_model_off_klein_reads_the_words_as_written(self):
        self.assertEqual(self.r["prepare_all"]["model_off"],
                         {"asked": 0, "box_hidden": True, "text": "hazlo sepia"})

    def test_editing_the_translation_keeps_it_in_the_field_without_running(self):
        e = self.r["translation_edit"]
        self.assertTrue(e["box_hidden"])
        self.assertEqual(e["calls"], 0)
        self.assertEqual(e["field"], "LLM POSITIVE a red apple")

    def test_modifier_text_can_be_improved_with_the_local_model(self):
        self.assertTrue(self.r["improve_ready"])
        r = self.r["replace_improved"]
        self.assertEqual(r["field"], "LLM POSITIVE a red apple")
        self.assertEqual(r["enhanced"], "LLM POSITIVE a red apple")  # used as is, no second pass
        self.assertEqual(r["error"], "")

    def test_modifier_text_improves_with_the_rules_when_the_llm_is_off(self):
        r = self.r["improve_rules"]
        self.assertTrue(r["field"].startswith("un jarrón azul, photorealistic"), r)
        self.assertEqual(r["result"], tr("enhanced_with", "en", engine="rules"))

    def test_the_estimate_is_shown(self):
        self.assertIn("Estimate", self.r["estimate"])

    def test_colour_from_the_docker(self):
        bw = self.r["colour_bw"]
        self.assertEqual(bw["error"], "")
        self.assertEqual(bw["layers"], ["Background", "Atelier desaturate"])
        self.assertEqual(self.r["colour_no_subject"], tr("error_no_subject", "en"))
        self.assertEqual(self.r["colour_per_object"]["error"], "")
        self.assertIn("Atelier desaturate", self.r["colour_per_object"]["layers"])

    def test_finish_finds_every_subject_and_takes_the_ones_picked(self):
        f = self.r["finish_subjects"]
        # the same job as Detect, with the subject field as its request
        self.assertEqual((f["top"], f["children"]), ("woman", ["face", "hand"]))
        self.assertFalse(f["subject_before"])
        # two picked: the subject is their union at document size
        self.assertEqual(f["union"], {"face": 255, "hand": 255, "woman_only": 0, "size": [120, 80]})
        self.assertEqual(f["label"], tr("subjects_picked", "en", names="face, hand"))
        self.assertTrue(f["preview"])
        self.assertEqual(f["focus"]["error"], "")
        # a job tags its layers with the image they came from ("Atelier focus · Background")
        self.assertTrue(any(n.startswith("Atelier focus") for n in f["focus"]["layers"]),
                        f["focus"]["layers"])
        self.assertEqual(f["cleared"], {"subject": True, "label": tr("subject_none", "en")})
        # a search by name replaces the picks: one subject at a time
        self.assertEqual(f["by_name"]["picked"], 0)
        self.assertEqual(f["by_name"]["label"], tr("subject_found", "en", name="cat", count=1))
        self.assertEqual(f["by_name"]["at_cat"], 255)

    def test_finishing_from_the_docker_needs_effects_and_the_subject(self):
        self.assertEqual(self.r["finish_no_subject"], tr("error_no_subject", "en"))
        self.assertEqual(self.r["finish_none"], tr("error_no_finishing", "en"))
        f = self.r["finishing"]
        self.assertEqual(f["error"], "")
        # every finishing runs as a job: the job line says it started and finished
        self.assertEqual(f["jobs"], [tr("apply_finishing", "en")])
        self.assertEqual(f["job_label"], tr("job_done", "en", job=tr("apply_finishing", "en")))
        self.assertIn("Atelier tone", f["layers"])
        self.assertIn("Atelier vignette", f["layers"])
        self.assertIn("Atelier focus", f["layers"])
        # each effect's strength slider: off until its effect is chosen; 150 % of the vignette's
        # usual opacity (120) reaches its layer
        self.assertEqual((f["strength_off"], f["strength_on"]), (False, True))
        self.assertEqual(f["vignette_opacity"], 180)
        plain, da3 = self.r["dof_plain"], self.r["dof_da3"]
        self.assertEqual((plain["error"], plain["depth_calls"]), ("", 0))
        self.assertEqual(plain["result"], tr("finishing_done", "en", count=1))
        self.assertIn("Atelier depth of field", plain["layers"])
        self.assertEqual(da3["error"], "")
        self.assertEqual(len(da3["depth_calls"]), 1)  # DA3 measured once, with the subject mask
        self.assertEqual(da3["result"], tr("finishing_done", "en", count=1) + "\n" +
                         tr("finishing_depth", "en"))

    def test_styles_klein_cannot_mix_are_not_offered_together(self):
        c = self.r["style_clash"]
        self.assertEqual((c["chosen"], c["shown"]), (["oil_impasto"], True))
        self.assertEqual(c["text"], tr("catalog_clash", "en", new="Watercolor", old="Oil impasto"))
        self.assertEqual(c["after"], [["oil_impasto", "chiaroscuro"], False])
        self.assertEqual(self.r["style_clash_regions"], ["oil_impasto", "watercolor"])
        self.assertEqual(self.r["style_clash_run"],
                         {"error": tr("error_style_clash", "en").format(new="Watercolor",
                                                                         old="Oil impasto"),
                          "calls": 0})

    def test_the_confirm_summary_shows_the_recipe_and_the_estimate(self):
        c = self.r["confirm"]
        self.assertIn(tr("summary_style", "en", style=tr("painting", "en")), c)
        self.assertIn(tr("summary_techniques", "en", techniques="oil_impasto 1, chiaroscuro 1"), c)
        self.assertIn(tr("summary_colour", "en", colour=tr("colour_sepia", "en")), c)
        self.assertIn(tr("finish_grain", "en"), c)
        self.assertIn("Estimate", c)

    def test_find_subject_and_mix_techniques_from_the_docker(self):
        s = self.r["subject"]
        self.assertEqual(s["error"], "")
        self.assertEqual(s["label"], tr("subject_found", "en", name="cat", count=1))
        self.assertTrue(s["mask"])
        m = self.r["mix"]
        self.assertEqual(m["error"], "")
        self.assertEqual([n for n in m["layers"] if n.startswith("Technique: ")],
                         ["Technique: Oil impasto", "Technique: Chiaroscuro"])
        self.assertTrue(m["result"].startswith(tr("mix_done", "en", layers="").strip()), m["result"])
        self.assertEqual(m["regions"], ["subject", "background"])
        self.assertEqual(m["masks"], ["background", "subject"])
        self.assertEqual((m["source"], m["strength"]), ("canvas", 0.4))
        self.assertTrue(m["prompt"].startswith("a woman in a red dress"), m["prompt"])
        self.assertTrue(all(m["buttons"].values()))

    def test_per_region_takes_the_selection_as_the_subject(self):
        # a selection (by hand, or Detect's "Make it the selection") beats Find subject, which
        # keeps only one object
        m = self.r["mix_selection"]
        self.assertEqual(m["error"], "")
        self.assertEqual(m["subject"], [255, 0])
        self.assertNotEqual(m["found_subject"], m["subject"])
        self.assertEqual(m["missing"], {"error": tr("error_no_region_subject", "en"), "calls": 0})
        # one technique per region: it paints only the selection, the rest stays as it is
        self.assertEqual(m["one"], {"regions": ["subject"], "error": ""})

    def test_applying_techniques_needs_a_description_when_the_model_cannot_write_it(self):
        n = self.r["mix_needs_description"]
        self.assertEqual(n["error"], tr("error_describe_canvas", "en"))
        self.assertEqual(n["calls"], 0)

    def test_the_techniques_are_described_with_their_share_of_the_image(self):
        text = self.r["technique_summary"]
        self.assertIn("70 % Vincent van Gogh", text)
        self.assertIn("30 % Watercolor", text)
        self.assertIn("swirling", text)  # each technique's own description

    def test_painters_with_a_reference_painting_are_marked(self):
        m = self.r["painting_mark"]
        self.assertEqual(m["gogh"]["text"], "\u25c6 Vincent van Gogh")
        self.assertEqual(m["gogh"]["tip"], tr("catalog_painting_tooltip", "en",
                                              painting="The Starry Night (1889)"))
        self.assertEqual(m["agnes"]["text"], "Agnes Martin")
        self.assertEqual(m["agnes"]["tip"], tr("catalog_no_painting_tooltip", "en"))
        self.assertEqual(m["legend"], tr("catalog_painting_legend", "en"))
        self.assertTrue(m["legend_shown"])
        self.assertIn(["\u25c6 Vincent van Gogh", tr("catalog_painting_tooltip", "en",
                                                      painting="The Starry Night (1889)")],
                      m["chosen"])  # JSON: lists
        self.assertIn(["Watercolor", ""], m["chosen"])

    def test_describe_runs_only_on_request(self):
        n = self.r["mix_not_described"]
        self.assertEqual(n["error"], tr("error_describe_canvas", "en"))
        self.assertEqual((n["described"], n["calls"]), (0, 0))
        r = self.r["describe_running"]
        self.assertTrue(r["bar"])
        self.assertEqual(r["label"], tr("prepare.describe", "en"))
        self.assertEqual(r["job"], tr("job_preparing", "en", job=tr("describe_canvas", "en")))
        self.assertTrue(self.r["describe_ready"])
        d = self.r["mix_described"]
        self.assertEqual(d["field"], "a cat and a dog playing cards")
        self.assertIn(tr("canvas_described", "en", text="a cat and a dog playing cards"), d["result"])
        self.assertEqual(d["calls"], 0)  # describing never applies
        self.assertEqual(d["png"], [True])
        self.assertTrue(d["bar_hidden"])
        self.assertEqual(d["default_strength"], 0.8)
        self.assertTrue(self.r["mix_after_describe"])
        self.assertEqual(d["prompt"], "a cat and a dog playing cards")  # not translated again
        self.assertEqual(d["error"], "")
        self.assertEqual(self.r["describe_needs_model"], tr("error_describe_needs_model", "en"))

    def test_with_the_edges_kept_an_empty_description_is_enough(self):
        kept = self.r["mix_empty_kept"]
        self.assertEqual(kept["prompt"], "")  # the job ran with no description
        self.assertNotEqual(kept["error"], tr("error_describe_canvas", "en"))

    def test_the_model_follows_the_requested_style(self):
        self.assertTrue(self.r["models_listed"])
        self.assertIn("RealVisXL_V5.0_fp16.safetensors", self.r["models_label"])
        self.assertIn("novaAnimeXL_ilV125.safetensors", self.r["models_label"])
        self.assertEqual(self.r["model_photo"], "RealVisXL_V5.0_fp16.safetensors")
        self.assertIn(tr("result_model", "en", model="RealVisXL_V5.0_fp16.safetensors"),
                      self.r["model_result"])
        self.assertEqual(self.r["model_anime"], "novaAnimeXL_ilV125.safetensors")
        self.assertEqual(self.r["model_mix"], "zavychromaxl_v80.safetensors")
        self.assertEqual(self.r["model_mix_sampler"], [30, 5.0, "dpmpp_2m"])  # the Settings tab's
        self.assertEqual(self.r["model_photo_sampler"], [30, 5.0])
        self.assertEqual(self.r["model_turbo"],  # a turbo model brings its own sampler settings
                         ["DreamShaperXL_Turbo_v2_1.safetensors", 8, 2.0, "dpmpp_sde"])
        self.assertEqual(self.r["model_after_mix"], "zavychromaxl_v80.safetensors")
        self.assertEqual(self.r["model_off"], "RealVisXL_V5.0_fp16.safetensors")

    def test_the_canvas_edges_are_kept_when_the_controlnet_is_installed(self):
        f = self.r["mix_fidelity"]
        self.assertEqual((f["default"], f["sent"], f["off"]), (0.45, 0.45, None))
        self.assertEqual(self.r["mix_style_reference"], {"default": 0.0, "sent_default": None,
                                                         "sent": 0.7})
        self.assertIsNone(self.r["mix_without_controlnet"])

    def test_people_are_painted_by_the_painting_model_when_it_is_installed(self):
        m = self.r["mix_people_model"]
        self.assertEqual((m["checked"], m["enabled"], m["sent"]),
                         (True, True, "PaintersCheckpoint_1.1.safetensors"))
        self.assertIsNone(m["off"])
        self.assertEqual(m["missing"], {"sent": None, "enabled": False})

    def test_faces_are_kept_by_default_and_people_get_the_full_technique(self):
        f = self.r["mix_faces"]
        self.assertEqual((f["default"], f["sent_default"], f["off"]), (0.6, 0.6, None))
        self.assertEqual(f["special"], "Off")
        p = self.r["mix_people"]
        self.assertEqual((p["default"], p["sent_default"], p["on"]), (0.0, None, 0.4))
        self.assertEqual(p["special"], "Same as the rest")

    def test_applying_techniques_needs_a_choice_and_something_on_the_canvas(self):
        self.assertEqual(self.r["mix_no_techniques"], tr("error_no_techniques", "en"))
        b = self.r["mix_blank"]
        self.assertEqual(b["error"], tr("error_empty_canvas", "en"))
        self.assertEqual(b["graphs"], 0)
        self.assertEqual(b["layers"], [])

    def test_a_modifier_text_is_translated_automatically_before_the_job(self):
        self.assertTrue(self.r["auto_ready"])
        a = self.r["auto_replace"]
        self.assertEqual(a["field"], "LLM POSITIVE a red apple")
        self.assertEqual(a["enhanced"], "LLM POSITIVE a red apple")
        self.assertEqual(a["error"], "")

    def test_modify_and_add_object_texts_are_translated_too(self):
        self.assertTrue(self.r["auto_modify_ready"])
        self.assertTrue(self.r["auto_add_ready"])
        for key, field in (("auto_modify", "modify_edit"), ("auto_add", "object_edit")):
            a = self.r[key]
            self.assertEqual(a["field"], "LLM POSITIVE a red apple", key)
            self.assertEqual(a["enhanced"], "LLM POSITIVE a red apple", key)
            self.assertEqual(a["error"], "", key)

    def test_without_the_llm_the_text_is_improved_by_rules_and_flagged(self):
        a = self.r["auto_rules"]
        self.assertTrue(a["enhanced"].startswith("un jarrón azul"), a)
        self.assertEqual(a["notice"], tr("notice_not_english", "en"))
        self.assertTrue(a["visible"])

    def test_local_model_status_and_start_button(self):
        self.assertTrue(self.r["llm_state_ready"])
        ready = self.r["llm_ready"]
        self.assertTrue(ready["checked"])
        self.assertTrue(self.r["llm_uncheck_kept"])  # a status probe does not override the user
        self.assertEqual(ready["label"], tr("llm_ready", "en", model="gemma3:4b"))
        self.assertFalse(ready["start_visible"])
        self.assertTrue(self.r["llm_down_ready"])
        down = self.r["llm_down"]
        self.assertFalse(down["checked"])
        self.assertTrue(down["enabled"])  # the user can still force the model attempt
        self.assertEqual(down["label"], tr("llm_down", "en"))
        self.assertTrue(down["start_visible"])
        self.assertTrue(self.r["llm_started_ready"])
        self.assertEqual(self.r["llm_started"]["label"], tr("llm_ready", "en", model="gemma3:4b"))
        self.assertTrue(self.r["llm_started"]["checked"])

    def test_the_local_model_starts_with_krita_once(self):
        self.assertTrue(self.r["llm_auto_ready"])
        self.assertEqual(self.r["llm_auto"], {"calls": 1, "checked": True, "start_visible": False,
                                              "label": tr("llm_ready", "en", model="gemma3:4b")})
        # a failed start leaves the manual button and the usual label, and is not retried
        self.assertEqual(self.r["llm_auto_failed"], {"calls": 1, "start_visible": True,
                                                     "label": tr("llm_down", "en")})

    def test_generate_translates_the_prompt_before_the_job(self):
        self.assertTrue(self.r["gen_llm_ready"])
        self.assertTrue(self.r["gen_ready"])
        g = self.r["generate_translated"]
        self.assertEqual(g["field"], "LLM POSITIVE a red apple")
        self.assertEqual(g["enhanced"], "LLM POSITIVE a red apple")
        self.assertEqual(g["error"], "")

    def test_expand_translates_the_prompt_with_the_model(self):
        self.assertTrue(self.r["expand_llm_ready"])
        e = self.r["expand_llm"]
        self.assertIn("LLM POSITIVE a red apple", e["prompts"])
        self.assertFalse(any("un gato" in text for text in e["prompts"]), e["prompts"])
        self.assertEqual(e["error"], "")

    def test_expand_without_the_model_flags_the_spanish_prompt(self):
        e = self.r["expand_rules"]
        self.assertTrue(e["prompts"][0].startswith("un gato en una mesa"), e["prompts"])
        self.assertEqual(e["notice"], tr("notice_not_english", "en"))
        self.assertTrue(e["visible"])

    def test_expand_with_an_empty_prompt_keeps_the_context_prompt(self):
        e = self.r["expand_empty"]
        self.assertIn(e["context"], e["prompts"][0])

    def test_the_interview_analyzes_references_and_applies_the_answers(self):
        self.assertEqual(self.r["interview_no_refs"], tr("error_no_references", "en"))
        self.assertTrue(self.r["interview_ready"])
        kinds = [kind for _, kind in self.r["interview_questions"]]
        self.assertEqual(kinds.count("checklist"), 2)
        self.assertIn("interview.color", [key for key, _ in self.r["interview_questions"]])
        i = self.r["interview"]
        self.assertEqual([(ref["reference"], "faces" in ref["take"])
                          for ref in i["section"]["references"]], [(1, False), (2, False)])
        self.assertEqual(i["colour"], "full")
        self.assertEqual(i["finishing"], [])
        self.assertTrue(i["summary"].startswith(tr("interview_ready", "en", take="")), i["summary"])
        self.assertEqual([item["data"]["subjects"] for item in i["generate_analysis"]],
                         [["woman"], ["cafe"]])
        self.assertEqual(i["generate_interview"]["color"], "full")
        self.assertEqual(i["generate_interview"]["references"][0]["reference"], 1)

    def test_technique_examples_render_in_the_grid(self):
        self.assertTrue(self.r["examples_ready"])
        e = self.r["examples"]
        self.assertEqual(e["labels"], [True, True])
        self.assertEqual(e["pixmaps"], [True, True])
        self.assertEqual(sorted(e["results"]), ["chiaroscuro", "oil_impasto"])
        self.assertEqual(e["result"], tr("examples_done", "en", count=2))
        self.assertTrue(all(e["buttons"].values()))

    def test_enhance_details_repaints_the_chosen_parts_at_the_chosen_strength(self):
        self.assertEqual(self.r["details_defaults"],
                         {"checks": {"face": True, "hand": True, "foot": True}, "strength": 0.4})
        run = self.r["details_run"]
        self.assertEqual(run["call"]["kinds"], ["face", "hand"])
        self.assertEqual(run["call"]["strength"], 0.55)
        self.assertEqual(run["error"], "")
        self.assertIn(tr("details_done", "en", faces=1, hands=2, feet=0), run["result"])
        self.assertEqual(self.r["details_none_checked"],
                         {"error": tr("error_details_none", "en"), "calls": 1})

    def test_enhance_details_can_repaint_only_what_the_user_marks(self):
        self.assertEqual(self.r["details_auto_state"],
                         {"auto": True, "kind_shown": False, "mark_shown": False})
        self.assertEqual(self.r["details_marked_state"],
                         {"kind_shown": True, "checks_enabled": False, "mark_shown": True})
        self.assertEqual(self.r["details_marked_no_mark"],
                         {"error": tr("error_no_mask_details", "en"), "calls": 0})
        run = self.r["details_marked_run"]
        self.assertEqual(run["call"], {"kind": "face", "strength": 0.55, "box": [10, 10, 20, 20]})
        self.assertEqual(run["error"], "")
        self.assertIn(tr("details_done", "en", faces=1, hands=0, feet=0), run["result"])

    def test_detect_shows_objects_with_their_parts_and_marks_the_chosen_ones(self):
        t = self.r["detect_tree"]
        self.assertEqual(t["listing"], [["clock", ["dial"]]])  # the user's text, model off
        self.assertEqual((t["top"], t["children"]), ("clock", ["dial"]))
        self.assertEqual(self.r["detect_none_checked"], tr("error_detect_none", "en"))
        m = self.r["detect_marked"]
        self.assertEqual((m["painted"], m["outside"], m["error"]), (255, 0, ""))
        self.assertTrue(m["tab"])  # the Replace tab is shown to run or retouch the mark
        self.assertIn(tr("detect_marked", "en", count=1, operation=tr("replace", "en")), m["result"])
        self.assertTrue(m["preview_gone"] and m["list_cleared"])
        self.assertEqual(self.r["detect_selection"], [20, 20, 10, 10])
        self.assertEqual(self.r["area_after_select"], tr("area.selection", "en"))
        s = self.r["selection_to_mark"]
        self.assertEqual((s["painted"], s["outside"], s["error"]), (255, 0, ""))
        self.assertTrue(s["deselected"])  # Krita would confine the brush to a live selection
        # the mark layer is ready for the brush or the eraser (None: headless Krita has no view)
        self.assertIn(s["active"], ("Atelier mark: modify", None))
        self.assertEqual(s["area"], tr("area.mark", "en"))
        self.assertEqual(s["result"], tr("selection_marked", "en"))
        self.assertEqual(self.r["selection_to_mark_empty"], tr("error_no_selection_to_mark", "en"))
        self.assertEqual(self.r["area_mark_and_selection"], tr("area.mark_over_selection", "en"))

    def test_a_click_in_the_list_colours_that_item_on_the_canvas(self):
        p = self.r["detect_preview"]
        self.assertTrue(p["shown"])
        self.assertEqual(p["dial"], [230, 0, 230, 255])  # BGRA magenta on the dial
        self.assertEqual(p["clock_only"], 0)  # only what was clicked is coloured
        self.assertTrue(self.r["detect_preview_other_tab"])  # another tab: no preview
        self.assertTrue(self.r["detect_preview_back"])  # back on Detect: shown again
        self.assertEqual(self.r["detect_cleared"], [True, True])

    def test_detect_asks_the_vision_model_or_uses_the_default_list(self):
        self.assertTrue(self.r["detect_with_model_ready"])
        d = self.r["detect_with_model"]
        self.assertEqual(d["requests"], [[True, "las manos", "es"]])
        self.assertEqual(d["listing"], [["woman", ["face", "hand"]]])
        self.assertEqual(d["labels"], ["mujer", "cara", "mano"])  # in the user's language
        self.assertEqual(self.r["detect_default"], ["person", "animal"])

    def test_save_everything_writes_the_generated_layers_with_automatic_names(self):
        s = self.r["save_all"]
        self.assertEqual(s["files"], ["save-ui_01_generated.png", "save-ui_02_andy-warhol.png",
                                      "save-ui_final_andy-warhol.png"])
        self.assertIn(tr("saved_files", "en", count=3, folder=s["folder"]), s["result"])
        self.assertEqual(s["error"], "")
        self.assertEqual(self.r["save_without_final"], ["save-ui_01_generated-2.png",
                                                        "save-ui_02_andy-warhol-2.png"])
        self.assertTrue(self.r["save_default_folder"].startswith("/pictures/Krita Atelier/"))
        self.assertTrue(self.r["save_default_folder"].endswith(" · save-ui"))

    def test_save_without_a_folder_makes_a_dated_folder_and_asks_about_recipes(self):
        d = self.r["save_dated"]
        self.assertEqual(d["recipes"]["folders"], ["rec-ui"])
        self.assertTrue(d["recipes"]["dated"])
        self.assertEqual(d["recipes"]["files"], ["rec-ui_01_generated.png", "rec-ui_final.png",
                                                 "recipes"])
        self.assertEqual(d["recipes"]["recipes"], ["20261121-101010-generate.json"])
        self.assertEqual(d["images"]["folders"], ["rec-ui-2"])  # same minute: its own folder
        self.assertEqual(d["images"]["files"], ["rec-ui_01_generated.png", "rec-ui_final.png"])
        self.assertEqual(d["None"]["folders"], [])  # Cancel saves nothing

    def test_six_groups_by_subject_each_with_its_sections(self):
        groups = ("create", "photo", "people", "landscape", "objects", "output")
        self.assertEqual(self.r["tabs"], [tr("group_" + g, "en") for g in groups])
        sections = {"create": ("create", "references", "techniques", "expand"),
                    "photo": ("straighten", "develop", "denoise", "sharpen", "finish",
                              "photoreal", "light", "upscale"),
                    "people": ("portrait", "details", "limbs", "faceswap", "wardrobe", "hair",
                               "expression"),
                    "landscape": ("landscape", "scene_cleanup"),
                    "objects": ("detect", "background", "transfer", "remove", "replace", "modify",
                                "humanize", "add", "integrate"),
                    "output": ("save", "settings")}
        self.assertEqual(self.r["sections"], {
            g: [tr("tab_" + k, "en") for k in keys] if keys else None
            for g, keys in sections.items()})
        for group, keys in sections.items():  # every section can be brought to the front
            for key in keys:
                self.assertEqual(self.r["show_tab"][key], [key, groups.index(group)], key)

    def test_one_tab_per_operation_with_its_own_run_button(self):
        buttons = self.r["tab_buttons"]
        for tab, run in (("create", "generate"), ("techniques", "mix"), ("remove", "remove_object"),
                         ("replace", "replace"), ("modify", "modify"), ("add", "add_object"),
                         ("integrate", "integrate"),
                         ("expand", "expand"), ("upscale", "upscale_x2"),
                         ("finish", "apply_finishing"), ("faceswap", "swap_faces"),
                         ("develop", "develop_auto"), ("background", "background_change"),
                         ("transfer", "transfer_bring")):
            self.assertIn(run, buttons[tab], tab)
        for tab in ("replace", "modify", "add", "integrate"):
            self.assertEqual(buttons[tab].count("mark_brush"), 1, tab)
            self.assertEqual(buttons[tab].count("clear_mark"), 1, tab)
        # Remove holds its own mark; Remove clutter and Smooth artifacts moved to Landscape
        self.assertEqual(buttons["remove"].count("mark_brush"), 1)
        self.assertNotIn("cleanup", buttons["remove"])
        scene = buttons["scene_cleanup"]
        self.assertEqual((scene.count("mark_brush"), scene.count("clear_mark")), (2, 2))
        for button in ("cleanup", "cleanup_find", "smooth", "smooth_find"):
            self.assertIn(button, scene)
        self.assertNotIn("mark_brush", buttons["create"])

    def test_background_tab_removes_and_changes_the_background_behind_the_subject(self):
        b = self.r["background_tab"]
        self.assertEqual(b["sources"], ["colour", "gradient", "image", "generated"])
        self.assertEqual(b["colour_fields"], [True, False])  # a colour: only the first one
        self.assertEqual(b["no_subject"], {"error": tr("error_background_no_subject", "en"),
                                           "calls": 0})
        self.assertEqual(b["removed"]["top"], ["Photo", "Subject"])
        self.assertFalse(b["removed"]["photo_visible"])
        self.assertIn(tr("background_removed", "en"), b["removed"]["result"])
        self.assertEqual(b["removed"]["error"], "")
        self.assertEqual(b["gradient_fields"], {"colours": [True, True], "photo": False,
                                                "text": False})
        c = b["changed"]
        self.assertEqual(c["error"], "")
        self.assertEqual(c["top"], ["Photo", "Subject", "New background", "Subject",
                                    "Subject light"])
        self.assertEqual((c["light"], c["shadow"], c["klein"]), (0.3, False, False))
        self.assertEqual(c["top_pixel"], [0, 0, 255, 255])  # BGRA: red at the top
        self.assertEqual(c["bottom_pixel"], [255, 0, 0, 255])  # blue at the bottom
        self.assertEqual(b["no_text"], {"error": tr("error_background_no_text", "en"),
                                        "calls": 0})
        self.assertEqual(b["no_photo"], tr("error_background_no_photo", "en"))

    def test_transfer_tab_brings_the_other_images_selection_into_the_picture(self):
        t = self.r["transfer_tab"]
        if "no_source" in t:  # only when no other image was open before the reference
            self.assertEqual(t["no_source"], tr("error_transfer_no_source", "en"))
        self.assertTrue(t["sources_have_reference"])
        self.assertTrue(t["sources_skip_front"])
        self.assertEqual(t["no_object"], {"error": tr("error_transfer_no_object", "en"),
                                          "calls": 1})
        b = t["brought"]
        self.assertEqual(b["error"], "")
        self.assertEqual(b["top"], ["Picture", "Transferred object"])
        self.assertEqual((b["box"], b["refine"]), ([10, 20, 100, 60], False))
        self.assertIn(tr("transfer_done", "en"), b["result"])

    def test_a_wide_panel_puts_the_groups_left_and_the_job_column_right(self):
        w = self.r["wide_layout"]
        self.assertFalse(w["start"])
        self.assertEqual(w["wide"], {"wide": True, "west": True, "side_right": True,
                                     "side_below": False})
        self.assertEqual(w["narrow"], {"wide": False, "west": False, "side_right": False,
                                       "side_below": True})

    def test_light_lab_presets_fill_the_controls_and_light_the_picture(self):
        li = self.r["light_tab"]
        self.assertEqual(li["families"], ["time", "weather", "studio", "indoor", "cinematic",
                                          "gels"])
        self.assertEqual(li["engines"], ["layers", "klein", "iclight"])
        self.assertEqual(li["regions"], ["whole", "subject", "background", "selection"])
        self.assertEqual(li["loop_controls"], ["top_left", 35, 70, True, False])
        self.assertEqual(li["setup"], {"roles": ["key", "rim"], "key": ["right", 3200],
                                       "rim": ["back"]})
        self.assertEqual(li["no_subject"], {"error": tr("error_light_no_subject", "en"),
                                            "calls": 0})
        lay = li["layers"]
        self.assertEqual((lay["error"], lay["region"], lay["depth"], lay["depth_calls"]),
                         ("", "whole", None, 0))
        self.assertEqual(lay["top"], ["Photo", "Atelier light"])
        self.assertIn(tr("light_done", "en"), lay["result"])
        self.assertEqual(li["before"], [False, tr("light_before", "en")])
        self.assertEqual(li["after"], [True, tr("light_after", "en")])
        r = li["relight"]
        self.assertEqual((r["error"], r["args"], r["region"]), ("", ["warm haze"], "whole"))
        self.assertEqual(r["top"], ["Photo", "Atelier light", "Atelier relight"])
        self.assertEqual(li["keep_enabled"], [False, True])  # IC-Light only
        from krita_atelier.workbench import light as lt
        co = li["coherence"]
        self.assertEqual(co["sunset_mood"], lt.preset("time", "sunset").mood)
        self.assertEqual(co["cold_mood"], "")  # 9000 K contradicts "red-orange sunset light"
        self.assertEqual((co["gel_kelvin"], co["kelvin_back"]), (False, True))
        self.assertEqual(co["engines"], {"layers": [False, True], "klein": [True, False],
                                         "iclight": [True, False]})
        m = li["iclight_missing"]
        self.assertEqual((m["error"], m["keep"]), (tr("error_iclight_missing", "en"), True))
        self.assertEqual(m["top"], ["Photo", "Atelier light", "Atelier relight"])
        ic = li["iclight"]
        self.assertEqual((ic["error"], ic["calls"]), ("", 2))
        self.assertEqual(ic["top"], ["Photo", "Atelier light", "Atelier relight",
                                     "Atelier relight"])
        s = li["saved"]
        self.assertEqual(s["families"][0], "user")
        self.assertEqual((s["family"], s["preset"], s["kelvin"], s["file"]),
                         ("user", "my loop", 3200, True))
        self.assertEqual(s["result"], tr("light_saved", "en").format(name="my loop"))

    def test_humanize_marks_which_animal_or_object_to_change(self):
        w = self.r["humanize_tab"]["which"]
        self.assertEqual(w["layer"], "Atelier mark: who")
        self.assertEqual(w["button"], tr("humanize_who_mark", "en"))
        self.assertEqual(w["tooltip"], tr("humanize_who_tooltip", "en"))
        self.assertTrue(w["busy"])  # off while a job runs
        self.assertTrue(w["cleared"])

    def test_a_marked_subject_is_named_by_the_vision_model_when_the_word_is_empty(self):
        from krita_atelier.workbench import humanize as hz
        n = self.r["humanize_tab"]["named"]
        self.assertEqual(n["pointers"], ["stroke", "stroke"])  # one picture per marked thing
        # the model's word is used once: the field and the mark start from zero after the run
        self.assertEqual((n["field"], n["args"], n["error"]), ("", ["cat"], ""))
        self.assertFalse(n["mark_after"])
        self.assertEqual(n["again"], {"args": ["dog"], "named": 3})
        self.assertEqual(n["typed"], {"field": "fox", "named": 3, "mark": True})
        self.assertTrue(n["looked"])  # the picture went to the vision model for its style
        self.assertEqual(n["medium"], str(hz.Medium(False, "pencil sketch")))
        self.assertIn(tr("humanize_medium", "en", medium="pencil sketch"), n["result"])
        u = n["unknown"]  # the vision model fails: Humanize still runs, without a style
        self.assertTrue(u["ran"])
        self.assertIsNone(u["medium"])
        self.assertIn(tr("humanize_medium_unknown", "en"), u["result"])
        self.assertEqual(n["kinds_error"], tr("error_humanize_kinds", "en", names="cat, teapot"))
        self.assertFalse(n["kinds_ran"])
        self.assertEqual(n["model_off"], tr("error_humanize_subject", "en"))

    def test_humanize_sends_the_subject_the_level_and_the_options(self):
        from krita_atelier.workbench import humanize as hz
        h = self.r["humanize_tab"]
        self.assertEqual(h["empty_error"], tr("error_humanize_subject", "en"))
        self.assertEqual(h["defaults"], {"kind": "animal", "room": 10,
                                         "strengths": dict.fromkeys(hz.ASPECTS, 50),
                                         "sliders_on": list(hz.DEFAULT_ASPECTS),
                                         "aspects": list(hz.DEFAULT_ASPECTS),
                                         "keep": list(hz.TRAITS)})

        def summary(each):
            return tr("humanize_summary", "en", changes=", ".join(tr(
                "humanize_trait", "en", trait=tr("humanize_aspect." + a, "en"), percent=v,
                level=tr("humanize_level." + hz.LEVELS[hz.level(v) - 1], "en").lower())
                for a, v in each.items()))
        self.assertEqual(h["summary_50"], summary(dict.fromkeys(hz.DEFAULT_ASPECTS, 50)))
        self.assertEqual(h["summary_80"], summary(dict.fromkeys(hz.DEFAULT_ASPECTS, 80)))
        self.assertEqual(h["summary_each"], summary({"eyes": 80, "limbs": 80, "posture": 30}))
        self.assertIn("Eyes 80 % (full)", h["summary_each"])
        self.assertEqual(h["nothing_summary"], tr("humanize_nothing", "en"))
        c = h["call"]
        self.assertEqual(h["error"], "")
        self.assertEqual((c["args"], c["kind"], c["strength"], c["room"], c["variants"]),
                         (["dog"], "animal", {"eyes": 80, "limbs": 80, "posture": 30}, 0.1, 2))
        self.assertIsNone(c["medium"])  # the local model is off: no style is detected
        self.assertEqual(c["enabled"], ["eyes", "limbs", "posture"])
        self.assertEqual(c["keep"], ["fur", "tail"])
        # standing upright at 30 % only sits it up straighter: its shape is not said to change
        self.assertNotIn(tr("humanize_shape_changed", "en"), h["result"])
        o = h["object"]
        self.assertEqual((o["skin_enabled"], o["keep_enabled"], o["call_kind"]),
                         (False, False, "object"))
        self.assertNotIn("skin", o["enabled"])
        self.assertFalse(o["legs_enabled"])  # an object's legs come with standing upright

    def test_each_look_tab_marks_who_to_change(self):
        w = self.r["looks_tab"]["who"]
        self.assertEqual(w["layer"], "Atelier mark: who")
        self.assertEqual(w["buttons"], [tr("look_who_mark", "en")] * 3)
        self.assertEqual(w["tooltip"], tr("look_who_tooltip", "en"))
        self.assertTrue(w["busy"])  # off while a job runs
        self.assertTrue(w["cleared"])

    def test_each_hairstyle_shows_its_thumbnail_and_the_chosen_one_a_preview(self):
        from krita_atelier.catalog import looks
        lr = self.r["looks_tab"]
        self.assertEqual(lr["hair_preview_none"], {"text": tr("look_hair_no_preview", "en"),
                                                   "pixmap": False})
        p = lr["hair_preview"]
        self.assertEqual((p["icons"], p["items"]), (len(looks.HAIRSTYLES), len(looks.HAIRSTYLES)))
        self.assertFalse(p["none_icon"])  # "(my words only)" has no picture
        self.assertTrue(p["bob_icon"])
        self.assertEqual(p["size"], [128, 128])
        self.assertEqual(p["tooltip"], tr("look_hair_preview_tooltip", "en"))
        self.assertEqual(p["wardrobe_icons"], 0)  # only the hairstyles have thumbnails

    def test_wardrobe_hair_and_expression_tabs_send_the_look_and_the_region(self):
        lk = self.r["looks_tab"]
        self.assertEqual(lk["tabs"], ["expression", "hair", "wardrobe"])
        self.assertEqual(lk["empty"], {"error": tr("error_look_empty", "en"), "calls": 0})
        self.assertEqual(lk["reduces"], {"error": tr("error_wardrobe_reduces", "en"), "calls": 0})
        h = lk["hair"]
        self.assertEqual(h["error"], "")
        self.assertEqual(h["args"], ["a chin-length bob, golden blonde, with a side part"])
        self.assertEqual((h["room"], h["variants"], h["region"]), (0.2, 2, None))
        self.assertEqual(h["top"], ["Photo", "Atelier hair variants"])
        self.assertIn(tr("look_variants_done", "en"), h["result"])
        self.assertEqual(lk["colour_only"], ["the same hairstyle, natural grey"])
        from krita_atelier.catalog import looks as hair_cat
        hc = lk["hair_coherence"]
        self.assertEqual(hc["buzz_colours"], [None] + list(hair_cat.hair_colours("buzz_cut")))
        self.assertEqual(hc["colour"], None)
        self.assertEqual(hc["long_colours"], [None] + list(hair_cat.HAIR_COLOURS))
        self.assertEqual(hc["kept"], "blue")
        e = lk["expression"]
        self.assertEqual((e["error"], e["args"], e["region"], e["has_room"]),
                         ("", ["a warm, gentle smile"], True, False))
        self.assertIn(tr("look_done", "en"), e["result"])
        self.assertEqual(e["intensity"], 3)
        self.assertEqual(lk["intensity_default"],
                         {"value": 3, "range": [1, 5], "label": tr("look_intensity.3", "en"),
                          "tooltip": tr("look_intensity_tooltip", "en"), "others": [True, True]})
        self.assertEqual(lk["intensity_strong_label"], tr("look_intensity.5", "en"))
        self.assertEqual(lk["intensity_strong"], 5)
        from krita_atelier.catalog import looks as cat
        c = lk["expression_coherence"]
        self.assertEqual(c["emotions"], [None] + list(cat.EMOTIONS))
        self.assertEqual(c["sad_actions"], [None] + list(cat.face_actions("sad")))
        self.assertNotIn("wink", c["sad_actions"])
        self.assertEqual(c["all_actions"], [None] + list(cat.FACE_ACTIONS))
        self.assertEqual(c["sad"], [["a sad expression"], "the eyes looking to the left"])
        self.assertEqual(c["kept_on_change"], "look_left")
        self.assertEqual(c["no_emotion"], {"intensity_enabled": False, "args": [""],
                                           "extra": "a playful wink"})
        self.assertEqual((c["wink_dropped"], c["intensity_back"]), (None, True))
        self.assertEqual(c["placeholder"], tr("look_details_placeholder_expression", "en"))
        self.assertNotIn("smile", c["placeholder"])  # the hint never suggests an expression
        self.assertEqual(c["action_label"], tr("look_action_tooltip", "en"))
        wc = lk["wardrobe_coherence"]
        self.assertEqual(wc["clothes"], [None] + list(cat.OUTFITS))
        self.assertEqual(wc["hat"], [None] + list(cat.GARMENT_LOOKS["hat"]))
        self.assertEqual(wc["hat_call"], [["a fedora"], "hat"])
        self.assertEqual(wc["photo"], {"choice_enabled": False, "args": [""]})  # fedora ignored
        self.assertTrue(wc["choice_back"])
        w = lk["wardrobe"]
        self.assertEqual((w["error"], w["args"], w["garment"], w["reference"], w["room"]),
                         ("", [""], "jacket", True, 0.05))

    def test_change_face_puts_the_reference_face_on_every_face_or_the_selected_ones(self):
        self.assertEqual(self.r["faceswap_no_reference"],
                         {"error": tr("error_no_face_reference", "en"), "calls": 0})
        a = self.r["faceswap_all"]
        self.assertEqual(a["error"], "")
        self.assertTrue(a["args"][-1].endswith("face-reference.png"), a["args"])
        self.assertEqual((a["selection"], a["restore"], a["detail"], a["look"]),
                         (None, True, 0.35, [True, True]))
        self.assertIn("Swapped face", a["layers"])
        self.assertEqual(self.r["faceswap_no_selection"],
                         {"error": tr("error_no_selection_faceswap", "en"), "calls": 0})
        self.assertEqual(self.r["faceswap_selected"], {"selection": True, "restore": False,
                                                       "detail": None, "look": [False, False],
                                                       "error": ""})
        m = self.r["faceswap_models"]  # the user picks the swap model; HyperSwap first
        self.assertEqual(m["data"], ["hyperswap_1a_256.onnx", "inswapper_128.onnx"])
        self.assertEqual(m["items"], [tr("swapper.hyperswap", "en"), tr("swapper.inswapper", "en")])
        self.assertEqual((m["current"], m["restore"]), ("hyperswap_1a_256.onnx", False))
        self.assertTrue(m["restore_inswapper"])  # inswapper's face needs the restoration
        self.assertEqual(m["called"], "inswapper_128.onnx")
        self.assertEqual(m["single"], [1, "inswapper_128.onnx"])
        self.assertEqual(self.r["faceswap_missing"],
                         {"error": tr("error_faceswap_missing", "en"), "calls": 0})

    def test_the_faces_to_change_are_picked_in_a_list(self):
        found = self.r["faces_found"]
        self.assertEqual(found["items"], [tr("faceswap_face", "en", number=1)])
        self.assertEqual(found["result"], tr("faceswap_found", "en", count=1))
        self.assertEqual(self.r["faces_picked"], {"radio": True, "preview": True})
        self.assertEqual(self.r["faces_swapped"], {"selection": True, "error": ""})
        self.assertEqual(self.r["faces_none_picked"],
                         {"error": tr("error_no_faces_chosen", "en"), "calls": 0})

    def test_every_new_layer_says_which_image_it_came_from(self):
        self.assertIn("Swapped face · Background", self.r["sources_tagged"])
        mixed = self.r["sources_mixed"]
        self.assertEqual(mixed["top"], "Swapped face · Background+foto dos")
        self.assertIn(tr("sources_mixed", "en", images="Background, foto dos"), mixed["result"])

    def test_one_image_is_consolidated_from_the_save_tab(self):
        self.assertEqual(self.r["sources_list"], ["Background", "foto dos"])
        final = self.r["sources_final"]
        self.assertEqual((final["top"], final["error"]), ("Final image · Background", ""))
        self.assertEqual(final["result"], tr("consolidated", "en", layer="Final image · Background"))

    def test_create_offers_photorealism_or_drawing_and_painting(self):
        self.assertEqual(self.r["create_defaults"], {"photo": True, "use_enabled": False})
        self.assertTrue(self.r["create_painting_use_enabled"])
        self.assertEqual(self.r["enhance_painting_plain"], ["painting", []])
        self.assertEqual(self.r["model_painting"], "zavychromaxl_v80.safetensors")

    def test_painting_techniques_with_weights_reach_the_enhancer(self):
        self.assertEqual(self.r["enhance_without_use"], ["photo", []])
        self.assertEqual(self.r["photo_without_techniques"], ["photo", []])
        args = self.r["enhance_painting"]["args"]
        self.assertEqual(args[1], "painting")
        self.assertEqual(args[2], [["oil_impasto", 0.7], ["sfumato", 1.0]])
        self.assertIn("(thick oil paint impasto, visible expressive brush strokes:0.7)",
                      self.r["enhance_painting"]["positive"])

    def test_references_reach_generate_and_layer_is_created(self):
        self.assertEqual(self.r["reference_default_weights"], [0.6, 0.6])
        g = self.r["generate"]
        self.assertEqual(g["references"], [["style.png", 0.4]])
        self.assertEqual((g["seed"], g["style"]), (11, "photo"))
        self.assertEqual(g["top_level"], ["Background", "Generated"])
        self.assertTrue(g["existing_unchanged"])
        self.assertIn(tr("result_layer", "en", layer="Generated"), g["result"])
        self.assertIn(os.sep + "Recipes" + os.sep + "ui · ", g["result"])  # not next to the photo
        self.assertEqual(g["error"], "")
        self.assertEqual(g["job"], tr("job_done", "en", job=tr("generate", "en")))

    def test_reference_role_region_and_mood_reach_generate(self):
        self.assertEqual(self.r["roles_no_selection"],
                         {"error": tr("error_no_reference_region", "en"), "checked": False})
        self.assertEqual(self.r["mood_described"], [True, "golden hour light, warm earthy tones"])
        g = self.r["roles_generate"]
        self.assertEqual((g["role"], g["weight"], g["error"]), ("style", 0.8, ""))
        self.assertEqual(g["region_size"], [200, 160])
        self.assertEqual((g["inside"], g["outside"]), (255, 0))
        self.assertEqual(g["mood"], "golden hour light, warm earthy tones")
        self.assertEqual(self.r["structure_region"], [False, False])
        # back on "everything" without a region (unticked by the structure role): today's pair
        self.assertEqual(len(self.r["general_again"]), 1)
        self.assertEqual(self.r["general_again"][0][1:], [0.8])

    def test_dropped_image_files_fill_references_and_the_face_field(self):
        d = self.r["drop_references"]
        self.assertEqual((d["accepted"], d["added"]), (True, ["look.png", "dropped_red.png"]))
        self.assertEqual((d["text_refused"], d["rows_after_text"]), (False, 2))
        self.assertEqual(self.r["drop_face"], {"page": True, "page_text": "look.png",
                                               "field": True, "field_text": "dropped_red.png"})

    def test_what_detect_picked_names_what_remove_takes_out(self):
        self.assertEqual(self.r["detect_names_remove"],
                         {"mark": "the clock and the dial", "error": "", "select": "the clock",
                          "replace": ""})

    def test_cleanup_finds_clutter_into_its_cyan_mark_then_fills_it(self):
        c = self.r["cleanup_section"]
        self.assertEqual(c["ticked"], {"cables": True, "poles": True, "lamps": True, "signs": True,
                                       "trash": True, "cones": True, "antennas": True,
                                       "people": False, "cars": False})
        self.assertEqual(c["area_before"], tr("area.none", "en"))
        # the local model checks the ticked kinds first; SAM looks only for what it sees
        self.assertEqual(c["asked"], [[True, ["poles", "signs"]]])
        f = c["find"]
        self.assertEqual((f["args"], f["error"]), ([["poles"]], ""))
        self.assertTrue(f["result"].startswith(tr("cleanup_found", "en", count=1)), f["result"])
        self.assertIn(tr("cleanup_not_seen", "en", kinds=tr("clutter.signs", "en")), f["result"])
        self.assertEqual(c["none_seen"], {"result": tr("cleanup_none_seen", "en"), "calls": 0})
        self.assertEqual(c["check_failed"]["args"], [["poles", "signs"]])
        self.assertIn(tr("cleanup_check_failed", "en"), c["check_failed"]["result"])
        self.assertEqual(c["model_off"], {"args": [["poles", "signs"]], "asked": 0})
        self.assertTrue(f["mark"])
        self.assertEqual(f["area"], tr("area.mark", "en"))
        self.assertEqual(f["remove_area"], tr("area.none", "en"))  # Remove keeps its own mark
        self.assertEqual(c["clean"], {"error": "", "layers": ["Cleaned"], "mark_left": False})
        # Remove with Klein comes first: the ticked kinds and the user's words, no mark
        k = c["klein"]
        self.assertEqual((k["args"], k["error"], k["added"]),
                         ([["poles", "cars"], " a red kiosk "], "", 1))
        self.assertEqual(k["texts"], [tr("cleanup_klein", "en"), tr("cleanup", "en")])
        self.assertEqual(k["primary"], [True, False])  # the mark's fill is the second way
        self.assertEqual(c["klein_nothing"], {"error": tr("error_cleanup_no_category", "en"),
                                              "calls": 0})
        self.assertEqual((c["fills"], c["fill_default"], c["fill_sent"]), (["mat", "lama"], "mat", "mat"))
        p = c["pieces"]  # the pole found is one piece in the mark's panel, named by its kind
        self.assertEqual(p["names"], [tr("clutter.poles", "en")])
        self.assertEqual((p["listed"], p["shown"]), (1, True))
        self.assertEqual(p["alpha"], [255, 0, 255])  # unticked it leaves the mark, ticked it is back
        self.assertEqual(p["result"], tr("piece_in", "en", piece=tr("clutter.poles", "en"),
                                         part=tr("cleanup_title", "en")))
        self.assertEqual(c["pieces_after_clean"], [])  # the mark used: nothing listed
        pt = c["points"]
        self.assertEqual(pt["none"], tr("points_none", "en"))  # no point painted: a refusal
        self.assertTrue(pt["layer"], pt)  # + Point: the points layer
        self.assertIn("Atelier points", pt["top"])  # near the top, over the photo
        self.assertEqual(pt["placing"], tr("points_placing_add", "en",
                                           part=tr("cleanup_title", "en")))
        f = pt["found"]
        self.assertEqual((f["error"], f["added"]), ("", 1))
        self.assertTrue(f["result"].startswith(tr("points_added", "en",
                                                  part=tr("cleanup_title", "en"))), f["result"])
        # the points layer is never one of the document's images (the test document has two)
        self.assertNotIn("Atelier points", f["result"])
        self.assertEqual(f["last"], tr("clutter.picked", "en"))
        self.assertFalse(f["layer_left"])
        self.assertEqual(f["centre"], 255)  # what SAM found is in the mark
        self.assertEqual(c["no_category"], {"error": tr("error_cleanup_no_category", "en"),
                                            "calls": 0})
        self.assertEqual(c["no_area"], {"error": tr("error_no_mask_cleanup", "en"), "calls": 0})

    def test_an_hdr_look_is_the_sliders_starting_point(self):
        h = self.r["develop_tab"]["hdr"]
        self.assertEqual(h["looks"], [None, "natural", "soft", "vivid", "dramatic", "detail"])
        self.assertEqual(h["values"], h["expected"])  # Automatic with the look on top
        self.assertEqual((h["draws"], h["error"]), (1, ""))
        self.assertEqual(h["result"], tr("develop_hdr_done", "en", look=tr("hdr.dramatic", "en")))
        self.assertIn("Detail", h["group"])  # the gritty-detail layer shows

    def test_develop_only_in_the_selection(self):
        z = self.r["develop_tab"]["zone"]
        self.assertEqual((z["no_selection"], z["checked"]), (tr("error_no_selection_zone", "en"), False))
        self.assertEqual(z["error"], "")
        self.assertTrue(z["button"])
        self.assertGreater(sum(z["left"]), sum(z["left_before"]), z)  # inside: developed
        self.assertEqual(z["right"], z["right_before"], z)  # outside: as it was
        # a new selection is followed at the next slider move: the old zone is back as it was
        self.assertEqual(z["moved_left"], z["left_before"], z)
        self.assertGreater(sum(z["moved_right"]), sum(z["right_before"]), z)
        self.assertGreater(sum(z["whole_right"]), sum(z["right_before"]), z)  # unticked: all
        self.assertFalse(z["button_off"])

    def test_develop_with_klein_sends_goals_and_sliders_then_sliders_fine_tune(self):
        k = self.r["develop_tab"]["klein"]
        self.assertEqual((k["args"], k["sent"], k["error"]), ([["sky"]], [40, 20], ""))
        # the sliders went into Klein's result: back to zero, Detail kept (Klein's is not)
        self.assertEqual(k["values"], {"brightness": 0, "contrast": 0, "shadows": 0,
                                       "highlights": 0, "local_contrast": 0, "detail": 20,
                                       "vibrance": 0})
        self.assertEqual(k["layers"], ["Atelier develop (Klein)", "Atelier develop"])
        self.assertEqual(k["result"], tr("develop_klein_done", "en"))
        self.assertEqual(self.r["develop_tab"]["klein_nothing"],
                         {"error": tr("error_develop_klein_nothing", "en"), "calls": 0})

    def test_develop_tab_is_live_automatic_and_reset(self):
        d = self.r["develop_tab"]
        self.assertEqual(d["sliders"], {"brightness": [-100, 100, 0], "contrast": [-100, 100, 0],
                                        "shadows": [0, 100, 0], "highlights": [0, 100, 0],
                                        "local_contrast": [0, 100, 0], "detail": [0, 100, 0],
                                        "vibrance": [-100, 100, 0]})
        self.assertFalse(d["has_apply"])  # the photo follows the sliders
        a = d["auto"]
        self.assertEqual((a["error"], a["calls"], a["draws"], a["draws_after"]), ("", 1, 1, 1))
        self.assertEqual(a["labels"], {k: str(v) for k, v in a["values"].items()})
        self.assertGreater(a["values"]["local_contrast"], 0)  # Automatic always adds a little
        self.assertTrue(a["group"])
        self.assertEqual(a["result"], tr("develop_done", "en", count=len(a["group"])))
        # moving two sliders draws once, after they pause, on the same layers
        self.assertEqual(d["live_before_pause"], 0)
        live = d["live"]
        self.assertEqual(live["draws"], 1)
        self.assertTrue(live["same_layers"])
        self.assertEqual(live["group"], ["Shadows", "Vibrance"])
        self.assertEqual(live["arg"], {"brightness": 0, "contrast": 0, "shadows": 40,
                                       "highlights": 0, "local_contrast": 0, "detail": 0,
                                       "vibrance": -20})
        self.assertEqual(live["result"], tr("develop_done", "en", count=2))
        r = d["reset"]
        self.assertEqual((r["group"], r["result"], r["values"], r["labels"]),
                         (None, tr("develop_removed", "en"), [0], ["0"]))
        self.assertEqual(r["draws"], 2)  # Reset removes the group without drawing it again

    def test_light_menus_have_five_sides_and_klein_add_uses_the_chosen_one(self):
        k = self.r["klein_calls"]
        sides = ["left", "right", "top", "bottom", "behind"]
        self.assertEqual(k["light_menus"], {"add": sides, "integrate": sides})
        self.assertEqual(k["add"]["error"], "")
        self.assertEqual(k["add"]["args"][:2], ["add", "un robot plateado"])
        self.assertEqual(k["add"]["light_from"], "behind")

    def test_portrait_tab_masks_preview_apply_and_discard(self):
        p = self.r["portrait_tab"]
        self.assertEqual(set(p["enabled_before"]), {False})
        a = p["analyzed"]
        self.assertEqual(a["items"], [tr("portrait_face", "en", number=1, width=200, height=200)])
        self.assertTrue(a["enabled"])
        self.assertEqual((a["result"], a["error"]),
                         (tr("portrait_found", "en", count=1, eligible=1), ""))
        k = p["picked"]
        self.assertEqual(set(k["enabled"]), {True})  # every part: a missing one can be painted
        self.assertEqual(k["masks_button"], [True, tr("portrait_masks_hide", "en")])
        self.assertEqual(k["top"], ["Background", "Atelier face 1 masks"])  # masks, no preview
        self.assertEqual(k["error"], "")
        # the fake SAM puts every part in the middle of the face: the lips belong lower
        missing = ", ".join(tr("part." + p, "en")  # no mouth shows; the eyes fill the middle
                            for p in ("teeth", "lips", "under_eyes"))
        self.assertIn(tr("portrait_parts_missing", "en", parts=missing), k["result"])
        self.assertEqual(k["edit_buttons"]["lips"],
                         tr("portrait_edit_mask", "en", colour=tr("colour.pink", "en")))
        self.assertEqual(k["edit_buttons"]["heal"],  # painted, never found: not listed missing
                         tr("portrait_heal_paint", "en", colour=tr("colour.white", "en")))
        live = p["live"]
        self.assertEqual((live["shown"], live["label"]), (["Eyes brightness"], "60"))
        self.assertEqual(live["top"], ["Background", "Atelier face 1", "Atelier face 1 masks"])
        self.assertEqual(live["result"], tr("portrait_done", "en", number=1, count=1))
        self.assertEqual(p["palette"], {"swatches": 11, "lips": 7, "strength": 50,
                                        "undertone": "neutral"})
        self.assertEqual(p["toned"]["error"], "")
        self.assertIn("Skin tone colour", p["toned"]["shown"])
        r = p["realistic"]
        self.assertEqual((r["error"], r["calls"]), ("", 1))  # painted once, intensity live
        self.assertIn("Skin tone (realistic)", r["shown"])  # shown when the job let go (S10)
        self.assertNotIn("Skin tone colour", r["shown"])
        self.assertEqual(p["compare"], [False, True])  # the preview hidden while pressed
        h = p["hidden"]
        self.assertEqual((h["version"], h["masks_visible"], h["text"]),
                         (1, False, tr("portrait_masks_show", "en")))
        self.assertIn("Eyes brightness", h["shown"])
        self.assertEqual(p["erase"], {"result": tr("mask_erasing", "en",
                                                   part=tr("part.lips", "en")),
                                      "asked": ["lips", "erase"]})
        e = p["edit"]
        self.assertEqual((e["masks_visible"], e["asked"], e["error"]), (True, ["lips", "add"], ""))
        self.assertEqual(e["result"], tr("portrait_editing", "en", part=tr("part.lips", "en"),
                                         colour=tr("colour.pink", "en")))
        ap = p["applied"]
        self.assertEqual((ap["top"], ap["error"]), (["Background", "Retouched face"], ""))
        self.assertEqual(ap["result"], tr("portrait_applied", "en", number=1))
        self.assertEqual((ap["enabled"], ap["slider"]), (False, 0))
        t = p["touch"]  # the preset on the eyes and eyebrows found; saturation kept, no lips
        self.assertEqual(t["sliders"], {"eyes.brightness": 20, "eyes.sharpness": 50,
                                        "eyes.saturation": -10, "eyebrows.sharpness": 40})
        self.assertEqual(t["shown"], ["Eyebrows sharpness", "Eyes brightness", "Eyes sharpness",
                                      "Eyes saturation"])
        self.assertEqual(t["result"], tr("portrait_final_touch_done", "en", parts="Eyes, Eyebrows"))
        self.assertEqual(p["discarded"], {"top": ["Background", "Retouched face"],
                                          "result": tr("portrait_discarded", "en", number=1)})
        s = p["small"]
        self.assertEqual(s["text"], tr("portrait_too_small", "en", number=1, width=100,
                                       height=100, min=180))
        self.assertFalse(s["enabled"])
        self.assertEqual(s["result"], tr("portrait_none_eligible", "en", min=180))
        self.assertEqual(s["parts_calls"], 0)  # a too small face is not retouched

    def test_landscape_tab_masks_preview_new_sky_and_apply(self):
        l = self.r["landscape_tab"]
        self.assertEqual(set(l["enabled_before"]), {False})
        a = l["analyzed"]
        self.assertEqual((a["areas"], a["error"]), (["sky", "vegetation", "water"], ""))
        self.assertEqual(set(a["enabled"]), {True})
        self.assertEqual(a["top"], ["Photo", "Atelier landscape masks"])
        m = l["menus"]
        skies = len(landscape_catalog.SKIES)
        self.assertEqual(len(m["sky"]["keys"]), skies + 1)  # every sky and your own photo
        self.assertEqual(m["sky"]["icons"], skies)  # every sky with its thumbnail
        self.assertEqual(m["sky"]["keys"][-1], "own")
        self.assertEqual((len(m["water"]["keys"]), m["water"]["icons"]), (11, 10))
        self.assertTrue(a["result"].startswith(tr("landscape_found", "en", areas="")[:7]))
        self.assertEqual(l["live"]["shown"], ["Vegetation saturation"])
        self.assertEqual(l["live"]["result"], tr("landscape_done", "en", count=1))
        sky = l["sky"]
        self.assertEqual((sky["calls"], sky["error"]), (1, ""))
        self.assertIn("New sky", sky["shown"])  # shown once the job let go of the panel
        self.assertIn("Sky light", sky["shown"])  # Match the light is on by default
        self.assertEqual(l["sky_again"], 1)  # painted once per sky
        self.assertEqual(l["water"]["args"], ["water", "whitecaps"])
        self.assertIn("New water", l["water"]["shown"])
        # each mask: Add to mask (the brush) and Erase (the eraser), side by side
        self.assertEqual(l["erase"], {"text": tr("mask_erase", "en"), "asked": ["water", "erase"],
                                      "result": tr("mask_erasing", "en",
                                                   part=tr("area.water", "en")),
                                      "masks_button": True})
        self.assertEqual(l["add"], {"text": tr("portrait_edit_mask", "en",
                                               colour=tr("colour.pink", "en")),
                                    "asked": ["water", "add"],
                                    "result": tr("portrait_editing", "en",
                                                 part=tr("area.water", "en"),
                                                 colour=tr("colour.pink", "en"))})
        self.assertEqual(l["soften"], {"text": tr("mask_soften", "en"), "asked": ["sky", "soften"],
                                       "result": tr("mask_softening", "en",
                                                    part=tr("area.sky", "en"))})
        # what the search found, piece by piece: left out, put back, or touched to go whole
        self.assertEqual(l["pieces"], {"listed": ["water", "sea"], "visible": True})
        self.assertEqual(l["piece_out"], {"result": tr("piece_out", "en", piece="water",
                                                       part=tr("area.water", "en")),
                                          "error": "", "included": [False, True]})
        self.assertEqual(l["picking"], {"armed": [["landscape", "water"]], "mode": "erase",
                                        "result": tr("pieces_picking", "en",
                                                     part=tr("area.water", "en"))})
        # the fake SAM finds water and sea on the same pixels: the dab touches both
        self.assertEqual(l["picked"], {"result": tr("pieces_removed", "en", pieces="water, sea"),
                                       "armed": [], "listed": [False, False],
                                       "included": [False, False]})
        r = l["refine"]  # Refine edge: debounced, from one base, kept with its button
        self.assertEqual((r["calls"], r["values"], r["error"]), (1, {"shift": 40, "feather": 30}, ""))
        self.assertEqual(r["result"], tr("refine_done", "en", part=tr("area.water", "en")))
        self.assertEqual(r["bases"], [["landscape", "water"]])
        self.assertEqual(l["refine_back"], {"feather": 30})
        self.assertEqual(l["kept"], {"bases": [], "sliders": [0, 0, 0]})
        f = l["follow"]  # the refined edge is kept first, then BiRefNet follows the photo
        self.assertEqual(len(f["calls"]), 1)
        layer, whole, _colour = f["calls"][0]
        self.assertTrue(whole)
        self.assertIn("water", layer.lower())
        self.assertEqual((f["error"], f["bases"], f["sliders"]), ("", [], [0, 0, 0]))
        self.assertEqual(f["result"], tr("refine_followed", "en", part=tr("area.water", "en")))
        self.assertEqual(f["text"], tr("refine_follow", "en"))
        self.assertIn("BiRefNet is not installed", l["follow_missing"])
        self.assertEqual(l["hidden"]["version"], 2)  # read back each time hidden (Touch, then here)
        self.assertIn("New sky", l["hidden"]["shown"])
        ap = l["applied"]
        # the clean up made before Apply stays under the retouch, tagged with the photo only
        # (the landscape preview is never one of the document's images)
        self.assertEqual(ap["top"], ["Photo", "Cleaned · Photo", "Retouched landscape"])
        self.assertEqual((ap["result"], ap["enabled"]), (tr("landscape_applied", "en"), False))

    def test_integrate_tab_runs_sdxl_or_klein_on_its_area(self):
        i = self.r["integrate_tab"]
        self.assertEqual(i["area"], tr("area.selection", "en"))
        self.assertTrue(i["mark_colour_button"])
        s = i["sdxl"]
        self.assertEqual(s["error"], "")
        self.assertEqual(s["args"], ["a yellow box"])
        self.assertEqual((s["light_from"], s["colour"], s["strength"], s["klein"]),
                         ("right", 0.5, 0.45, False))
        self.assertEqual(s["layers"], ["Integrated colour", "Integrated object"])
        self.assertEqual((s["shadow_ticked"], s["contact_shadow"]), (True, True))  # on by default
        self.assertEqual(i["strength_with_klein"], {"enabled": True, "value": 1.0,
                                                    "range": [0.1, 1.0]})
        self.assertEqual(i["klein"], {"klein": True, "error": "", "strength": 0.7})
        self.assertEqual(i["sdxl_strength_back"], 0.45)  # each model keeps its own value
        self.assertEqual(i["no_area"], tr("error_no_mask_integrate", "en"))
        self.assertEqual(i["describe_button"], {"text": "the yellow square", "error": "", "calls": 0})
        self.assertEqual(i["auto_described"], {"args": ["the yellow square"],
                                               "text": "the yellow square"})

    def test_remove_can_take_the_objects_shadow(self):
        r = self.r["remove_shadow"]
        self.assertEqual(r["default"], {"ticked": False, "light_enabled": False,
                                        "box": [80, 20, 20, 60]})  # unchanged unless asked
        self.assertTrue(r["light_enabled"])
        self.assertEqual(r["calls"], ["left"])
        x, y, w, h = r["grown"]
        # lit from the left: it grows to the right (only a soft margin of a few px elsewhere)
        self.assertTrue(abs(x - 80) <= 4 and abs(y - 20) <= 4, r["grown"])
        self.assertGreater(x + w, 100 + 20)
        self.assertGreaterEqual(h, 60)

    def test_reduce_noise_is_live_and_the_ai_needs_its_model(self):
        dn = self.r["denoise_tab"]
        self.assertEqual(dn["methods"], ["wavelet", "ai"])
        self.assertEqual((dn["first"], dn["error"]), (["Noise reduction"], ""))
        self.assertEqual(dn["live"], [30])  # the strength alone, live
        self.assertEqual(dn["ai_error"], tr("error_denoise_model_missing", "en"))
        self.assertEqual(dn["removed"], [tr("denoise_removed", "en"), []])

    def test_sharpen_is_live_after_the_first_click(self):
        sp = self.r["sharpen_tab"]
        self.assertEqual(sp["methods"], ["high_pass", "unsharp", "edges"])
        self.assertFalse(sp["threshold_enabled_high_pass"])  # the unsharp mask's control
        self.assertEqual(sp["before_click"], 0)  # nothing drawn until Sharpen
        self.assertEqual((sp["first"], sp["error"]), (1, ""))
        self.assertEqual(sp["live"], 1)  # a slider then redraws by itself
        self.assertEqual(sp["live_arg"], ["unsharp", 70, 3, 0])
        self.assertEqual(sp["layers"], ["Atelier sharpen"])
        self.assertEqual(sp["removed"], [tr("sharpen_removed", "en"), []])
        self.assertEqual(sp["separate"], ["Frequency separation"])

    def test_straighten_measures_and_levels_in_one_click(self):
        st = self.r["straighten_tab"]
        self.assertEqual(st["none"], tr("error_straighten_nothing", "en"))
        f = st["filled"]  # by default the corners are painted, nothing is cropped
        self.assertEqual((f["ticked"], f["error"]), (True, ""))
        self.assertEqual(f["layers"], ["Straightened", "Straightened corners"])
        self.assertIn(tr("straighten_done_filled", "en", roll="+10.0", pitch="+0.0"), f["result"])
        self.assertEqual(st["error"], "")  # unticked: zoomed instead
        self.assertIn("+10.0", st["result"])
        self.assertNotIn(tr("straighten_done_filled", "en", roll="+10.0", pitch="+0.0"),
                         st["result"])

    def test_flatten_what_is_visible_from_any_section(self):
        f = self.r["flat_button"]
        self.assertEqual((f["error"], f["calls"], f["layers"]), ("", 1, ["Flat image"]))
        self.assertEqual(f["result"], tr("flat_done", "en", layer="Flat image"))
        self.assertTrue(f["in_save_list"])  # the flat image is one of the document's images

    def test_a_clean_up_redraws_the_new_sky_over_what_it_removed(self):
        c = self.r["landscape_tab"]["clean_after"]
        self.assertEqual(c, {"error": "", "redrawn": True, "cleaned_under": True})

    def test_flatten_completely_asks_first_then_leaves_one_layer(self):
        f = self.r["flat_all_button"]
        self.assertEqual(f["no"], {"asked": 1, "same": True, "calls": 0})
        self.assertEqual((f["error"], f["calls"]), ("", 1))
        self.assertEqual(f["layers"], ["Flat image"])
        self.assertEqual(f["result"], tr("flat_all_done", "en"))
        # what the plugin knew about the old layers is forgotten
        self.assertEqual((f["pieces"], f["added"], f["integrate_hidden"]), ({}, None, True))

    def test_integrate_is_the_step_after_add_and_takes_a_pasted_layer(self):
        st = self.r["klein_calls"]["integrate_step"]
        self.assertEqual((st["hidden_before"], st["shown"]), (True, True))  # shown once added
        self.assertEqual(st["error"], "")
        self.assertTrue(st["mark"])  # the added object is Integrate's mark
        self.assertEqual((st["centre"], st["corner"]), (255, 0))
        self.assertEqual(st["what"], st["object"])  # its name and light come along
        self.assertEqual(st["light"], "behind")
        self.assertEqual(st["tab"], "integrate")
        self.assertEqual(st["result"], tr("integrate_step_ready", "en"))
        self.assertEqual(st["no_layer"], tr("error_integrate_no_layer", "en"))

    def test_model_menus_choose_klein_per_tab(self):
        m = self.r["model_menus"]
        self.assertEqual(m["tabs"], ["create", "techniques", "remove", "replace", "modify", "add",
                                     "integrate", "expand", "photoreal", "background", "details",
                                     "faceswap"])
        self.assertEqual(m["defaults"], ["sdxl"] * 12)
        self.assertEqual(m["fixed"], ["expand", "details"])
        self.assertEqual(m["klein_item_missing"], False)
        self.assertEqual(m["klein_tooltip_missing"], tr("model_klein_missing", "en", files=(
            "flux-2-klein-4b-Q4_K_M.gguf, qwen_3_4b_fp4_flux2.safetensors, flux2-vae.safetensors")))
        self.assertEqual(m["klein_item_ready"], True)
        k = self.r["klein_calls"]
        self.assertEqual(k["generate"], {"args": ["un zorro en la nieve", []],
                                         "references": 3, "error": ""})
        self.assertEqual(k["sdxl_generate_calls"], 0)
        self.assertEqual(k["modify_without_mark"], {"call": "edit", "args": ["hazlo acuarela"]})
        self.assertEqual((k["remove_field_sdxl"], k["remove_field_klein"]), (False, True))
        self.assertTrue(k["describe_button_klein"])
        self.assertEqual(k["auto_described"], {"text": "the yellow square", "png": True,
                                               "calls": 1})
        self.assertEqual(k["describe_button_click"], {"text": "the green bush", "error": "",
                                                      "calls": 0})
        self.assertEqual(k["remove_empty"], {"error": tr("error_empty_remove_klein", "en"),
                                             "calls": 0})
        self.assertEqual(k["remove"], {"call": "edit_marked", "kind": "remove",
                                       "text": "the yellow square"})
        self.assertFalse(k["remove_fill_sdxl"])  # SDXL never needs a name
        # nothing named: Clean up's MAT fill on the remove mark, not Klein (which kept the flat
        # grey patch as an object on a real photo)
        lm = k["limbs"]  # Fix limbs: People, the text and a mark first, then Klein's fix_limbs
        self.assertEqual(lm["group"], "people")
        self.assertEqual(lm["empty"], tr("error_empty_limbs", "en"))
        self.assertEqual(lm["no_mask"], tr("error_no_mask_limbs", "en"))
        self.assertEqual(lm["call"], {"text": "both arms raised above the head", "error": "",
                                      "layers": ["Fixed limbs"]})
        self.assertEqual(k["remove_fill"], {"enabled": True, "klein_calls": 0, "described": 0,
                                            "cleaned": {"operation": "remove", "fill": "mat",
                                                        "layer": ["Removed object",
                                                                  "Removed area"]}})
        erase = k["remove_erase"]
        self.assertEqual((erase["klein_calls"], erase["fill"], erase["cleaned"], erase["error"]),
                         (1, True, 0, ""))
        self.assertEqual(list(erase["args"])[-2:], ["remove", ""])
        self.assertTrue(k["remove_fill_with_enabled"])
        self.assertEqual(k["remove_fill_with"], {"text": "la pared beige", "fill": True})
        self.assertEqual(k["sdxl_only_disabled"], {"techniques": False,
                                                   "modify": [True, 1.0, 1.0],
                                                   "faceswap": False})
        self.assertEqual(k["sdxl_again_enabled"], True)
        # Intensity stays usable with Klein (the opacity of its repaint) and reaches 1 there only
        self.assertEqual(k["strength_with_klein"], {"enabled": True, "max": 1.0})
        self.assertEqual(k["paintings_klein"], {"enabled": True, "checked": True,
                                                "text": tr("technique_paintings", "en")})
        self.assertFalse(k["paintings_sdxl"])  # SDXL has no image 2
        p = k["painting_mix"]
        self.assertEqual((p["use_paintings"], p["error"]), (True, ""))
        self.assertIn(tr("painting_used", "en", painter="Vincent van Gogh",
                         title="The Starry Night", year="1889"), p["result"])
        self.assertEqual(k["strength_max_sdxl"], 0.95)
        # back on SDXL the people model option follows its install state again (not installed here)
        self.assertEqual(k["people_model_after_toggle"], False)

    def test_buttons_reenabled_and_engine_runs_off_the_gui_thread(self):
        g = self.r["generate"]
        self.assert_all_enabled(g["buttons"])
        self.assertFalse(g["cancel_enabled"])
        self.assertTrue(g["engine_on_main_thread"])
        self.assertFalse(any(g["engine_on_main_thread"]), "engine calls ran on the GUI thread")

    def test_remove_without_selection_shows_message_and_changes_nothing(self):
        r = self.r["remove_no_selection"]
        self.assertEqual(r["error"], tr("error_no_selection_remove", "en"))
        self.assertEqual(r["graphs"], 0)
        self.assertTrue(r["unchanged"])
        a = self.r["add_no_selection"]
        self.assertEqual((a["error"], a["graphs"]), (tr("error_no_selection_add", "en"), 0))

    def test_remove_and_add_object_with_selection(self):
        self.assertEqual(self.r["remove"]["top_level"][-1], "Removed object")
        self.assertEqual(self.r["remove"]["error"], "")
        self.assertTrue(self.r["remove"]["selection_used_up"])  # the selection it used is gone
        a = self.r["add_object"]
        self.assertEqual(a["error"], "")
        self.assertEqual(a["top_level"][-2:], ["Added object", "AI refine"])
        self.assertEqual(a["call"], {"feet_x": 80, "feet_y": 80, "height": 30, "light_from": "right"})
        self.assertTrue(a["prompt"][0].startswith("a small ferret, photorealistic"), a["prompt"])

    def test_add_object_takes_its_size_from_the_scene(self):
        self.assertTrue(self.r["add_scale_default"])  # on by default
        s = self.r["add_scaled"]
        # the fake SAM's person, car, bus and bicycle stand on one line (feet 120, 80 px tall;
        # the door is a car's): eye level on the median, 26.7 px/m at the mark's feet (80)
        self.assertEqual((s["error"], s["measured"], s["feet_y"], s["height"]), ("", 1, 80, 45))
        self.assertIn(tr("size_from_scene", "en", metres="1.7", px=45, mark=30, count=4),
                      s["result"])
        u = self.r["add_scaled_unknown"]
        self.assertEqual((u["error"], u["height"], u["llm"]), ("", 30, False))
        self.assertIn(tr("size_unknown", "en"), u["result"])

    def test_expand_and_upscale(self):
        self.assertEqual(self.r["expand"], {"canvas": [240, 160], "top": "Expanded area", "error": ""})
        self.assertTrue(self.r["expand_zero"]["error"].startswith(tr("error_value", "en", detail="")))
        self.assertEqual(self.r["expand_zero"]["canvas"], [240, 160])
        u = self.r["upscale"]
        self.assertEqual((u["canvas"], u["top"], u["error"], u["factor"]), ([480, 320], "AI upscale", "", [2]))
        self.assertEqual((u["clean"], u["clean_box"]), (False, [tr("upscale_clean", "en"), False]))

    def test_errors_are_readable_text(self):
        self.assertEqual(self.r["invalid_seed"], tr("error_invalid_seed", "en"))
        c = self.r["comfy_error"]
        # what to do in the message, the technical text in its tooltip
        self.assertEqual(c["error"], tr("error_comfy_unreachable", "en"))
        self.assertEqual(c["tooltip"], "ComfyUI not reachable at http://127.0.0.1:8188: refused")
        self.assertEqual(c["tooltip_after"], "")
        self.assertNotIn("Traceback", c["error"])
        self.assertEqual(c["job"], tr("job_failed", "en", job=tr("generate", "en")))
        self.assert_all_enabled(c["buttons"])
        self.assertTrue(c["layers_unchanged"])
        self.assertEqual(self.r["no_document"], tr("error_no_document", "en"))

    def test_cancel_interrupts_running_job(self):
        c = self.r["cancel"]
        self.assertFalse(any(c["during"]["buttons"].values()), c["during"])
        self.assertTrue(c["during"]["cancel_enabled"])
        self.assertEqual(c["during"]["job"], tr("job_running", "en", job=tr("generate", "en")))
        self.assertEqual(c["interrupts"], 1)
        self.assertEqual(c["error"], tr("cancelled", "en"))
        self.assertEqual(c["job"], tr("job_cancelled", "en", job=tr("generate", "en")))
        self.assert_all_enabled(c["buttons"])
        self.assertFalse(c["cancel_enabled"])
        self.assertTrue(c["layers_unchanged"])

    def test_cancel_during_the_last_engine_call_commits_nothing(self):
        c = self.r["cancel_download"]
        self.assertEqual(c["interrupts"], 1)
        self.assertEqual(c["job"], tr("job_cancelled", "en", job=tr("generate", "en")))
        self.assertEqual(c["error"], tr("cancelled", "en"))
        self.assertEqual(c["new_layers"], [])
        self.assertEqual(c["new_recipes"], [])
        self.assert_all_enabled(c["buttons"])
        self.assertFalse(c["cancel_enabled"])

    def test_unsaved_document_warning_is_shown(self):
        u = self.r["unsaved"]
        self.assertIn(tr("warning_document_not_saved", "en"), u["result"])
        self.assertEqual(u["top_level"], ["Background", "Generated"])

    def test_edited_enhanced_prompts_are_used_by_generate(self):
        self.assertEqual(self.r["edited_prompts"], ["EDITED NEGATIVE", "EDITED POSITIVE lighthouse"])

    def test_prompt_changed_after_enhance_is_enhanced_again(self):
        texts = self.r["stale_prompts"]["texts"]
        self.assertFalse(any("EDITED" in t for t in texts), texts)
        self.assertTrue(any(t.startswith("a castle at dawn") for t in texts), texts)
        self.assertTrue(self.r["stale_prompts"]["positive_field"].startswith("a castle at dawn"))

    def test_second_job_during_a_running_job_is_ignored(self):
        r = self.r["reentry"]
        self.assertEqual(r["extra_runs"], 0)
        self.assertTrue(r["cancel_enabled"])
        self.assertEqual(r["interrupts"], 1)
        self.assert_all_enabled(r["buttons"])

    def test_destroying_the_panel_mid_job_raises_nothing(self):
        self.assertEqual(self.r["destroyed_mid_job"], [])

    def test_picker_search_and_menus(self):
        self.assertEqual(self.r["picker_search_first"], ["pablo_picasso:tauromaquia"])
        self.assertTrue(self.r["picker_style_mode_has_surrealism"])
        self.assertTrue(self.r["picker_painter_mode_has_matta"])
        popular = self.r["picker_popular"]
        self.assertEqual(popular["tabs"], ["By style", "By painter", "Popular"])
        self.assertTrue(popular["has_minecraft"])
        self.assertTrue(popular["first_expanded"])
        self.assertTrue(popular["heading_chosen"])  # nothing added
        self.assertFalse(popular["heading_example"])
        self.assertEqual(popular["style_example"], [True, True])

    def test_picker_choices_reach_the_enhancer(self):
        e = self.r["picker_enhance"]
        self.assertEqual([list(t) for t in e["techniques"]],
                         [["pablo_picasso:tauromaquia", 1.0], ["salvador_dali", 0.8]])
        self.assertIn("Pablo Picasso", e["positive"])
        self.assertIn("Salvador Dal", e["positive"])
        self.assertEqual(self.r["picker_cleared"], [])

    def test_mark_with_brush_reports_the_brush_color_and_size(self):
        b = self.r["brush_status"]
        self.assertEqual(b["text"], tr("mark_ready_brush", "en", size=mark_brush_size(480, 320),
                                             colour=tr("colour.red", "en")))
        self.assertEqual(b["top"], "Atelier mark: remove")

    def test_mark_with_brush_paints_even_after_the_eraser(self):
        self.assertEqual(self.r["brush_reset"], {"preset": "BASIC-1", "blend": "normal",
                                                 "opacity": 1.0, "eraser_on": False})

    def test_every_mask_panel_has_line_and_polygon(self):
        p = self.r["mask_polygon"]
        self.assertEqual(p["buttons"], [tr("mask_line", "en"), tr("mask_polygon", "en")])
        self.assertTrue(p["portrait"])
        self.assertTrue(p["details"])  # Enhance details has the same tools as every mark
        self.assertEqual([k for k, ok in p["chips"].items() if not ok], [])  # chip = paint
        self.assertEqual(p["status"], tr("mask_polygoning", "en", part=tr("tab_remove", "en")))
        self.assertFalse(p["old_selection_painted"])  # only a new polygon counts
        self.assertEqual((p["painted"], p["outside"]), (255, 0))  # the polygon is in the mark
        self.assertEqual((p["taken_away"], p["still_there"]), (0, 255))  # Polygon −
        self.assertFalse(p["selection_left"])  # cleared for the next polygon
        self.assertEqual(p["line_status"], tr("mask_lining", "en", part=tr("tab_remove", "en")))
        self.assertEqual(p["after_line"], 0)  # Line chosen: a new selection is left alone
        self.assertTrue(p["kept_selection"])

    def test_back_to_photo_on_the_whole_picture_or_the_selection(self):
        b = self.r["back_to_photo"]
        self.assertEqual((b["group"], b["button"]), ("photo", tr("back_to_photo", "en")))
        self.assertEqual(b["strength"], [0.1, 1.0, 0.5])
        self.assertEqual(b["no_selection"], {"error": tr("error_no_selection_zone", "en"),
                                             "calls": 0})
        s = b["sdxl"]
        self.assertEqual(s["error"], "")
        self.assertEqual(s["call"], {"klein": False, "strength": 0.7, "zone": [120, 80, 255, 0],
                                     "description": "", "has_settings": True})
        self.assertIn("Back to photo", s["layers"])
        k = b["klein"]
        self.assertEqual(k["error"], "")
        self.assertEqual((k["call"]["klein"], k["call"]["zone"]), (True, None))
        self.assertFalse(k["improve_enabled"])  # Klein reads the user's words as written
        self.assertTrue(b["alternate_at_one"])  # one pass alternating: one SDXL and one Klein
        # 3 passes alternating from SDXL: each runs both models
        self.assertEqual(b["passes"]["models"], ["sdxl", "klein"] * 3)
        self.assertEqual(b["passes"]["error"], "")
        self.assertEqual(b["passes"]["layers"][-6:],
                         [f"Back to photo (pass {n} of 6)" for n in range(1, 7)])
        # "What it shows" left empty: the picture is described first and that text is used
        caption = "a red barn beside a green field under an orange sunset sky"
        self.assertEqual(b["described"], {"asked": 1, "png": True, "field": caption,
                                          "description": caption, "error": ""})
        self.assertEqual(b["not_described"], {"asked": 1, "description": ""})

    def test_a_mark_used_up_forgets_its_pieces_and_refine_edge(self):
        m = self.r["mark_life"]
        self.assertEqual((m["calls"], m["error"]), (1, ""))
        self.assertIn("mark:remove", m["applied"])  # Touch to remove goes out before the job
        self.assertFalse(m["mark_left"])
        self.assertEqual((m["refine_left"], m["picking_left"]), ([], []))
        self.assertEqual(m["refine_after_new_mark"], [])  # a new mark: Refine starts from it
        self.assertEqual(self.r["mark_life_area"], tr("area.none", "en"))  # current after a job
        self.assertEqual(m["klein_no_area"], {"error": tr("error_no_selection_remove", "en"),
                                              "jobs": []})  # said before any job starts
        self.assertEqual(self.r["subject_other_photo"], {"error": tr("error_no_subject", "en"),
                                                         "forgotten": True})

    def test_another_photo_starts_with_empty_texts_and_each_keeps_its_own(self):
        s = self.r["switch"]
        self.assertEqual(s["same"]["prompt"], "a red boat")
        self.assertEqual({k: s["new"][k] for k in ("prompt", "remove", "subject", "details",
                                                    "light")},
                         {"prompt": "", "remove": "", "subject": "", "details": "", "light": ""})
        self.assertEqual((s["new"]["seed"], s["new"]["folder"], s["new"]["url"], s["new"]["spin"]),
                         ("42", "/tmp/atelier-out", s["url"], 75))
        self.assertEqual({k: s["back"][k] for k in ("prompt", "remove", "subject", "details",
                                                     "light")},
                         {"prompt": "a red boat", "remove": "lamp post", "subject": "cat",
                          "details": "blue coat", "light": "warm sunset"})
        self.assertEqual(s["back_b"], "a castle")

    def test_docker_wraps_the_panel(self):
        self.assertEqual(self.r["docker"], {"title": "Krita Atelier", "panel": "AtelierPanel"})


@unittest.skipUnless(KRITA, "set ATELIER_KRITA_IT=1 to run against the real Krita")
class KritaWorkerQuitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_dir = Path(tempfile.mkdtemp(prefix="atelier-krita-quit-"))
        cls.result = run_krita_module("worker_quit", cls.out_dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out_dir, ignore_errors=True)

    def test_quitting_krita_does_not_wait_for_the_engine_call(self):
        self.assertTrue(self.result["ok"], self.result.get("error"))
        self.assertEqual(self.result.get("error"), "ComfyError")
        self.assertLess(self.result["elapsed_ms"], 1000, self.result)


if __name__ == "__main__":
    unittest.main()