"""Headless check (run with scripts/krita-headless.sh): build the AtelierPanel with a fake engine
and a headless document, drive it like a user (set text, click buttons) and write the observed
effects as JSON to $ATELIER_RESULT."""
import json
import os
import threading
import traceback

from operations_fake import FakeEngine, new_document, snapshot


class PanelEngine(FakeEngine):
    """FakeEngine plus what the panel needs: interrupt, is_reachable, failure and blocking modes,
    and the thread each call ran on."""

    def __init__(self, reachable=True):
        super().__init__()
        self.reachable = reachable
        self.fail_with = None
        self.block = False
        self.interrupts = 0
        self.call_threads = []
        self._released = threading.Event()
        self.pause_at = None  # sampler step at which run() waits for `resume`
        self.resume = threading.Event()
        self.block_download = False

    def _record(self):
        self.call_threads.append(threading.current_thread() is threading.main_thread())

    def upload(self, path, name=None):
        self._record()
        return super().upload(path, name)

    def run(self, graph, timeout=600, progress=None):
        from krita_atelier.comfyui.client import ComfyError
        self._record()
        if self.fail_with is not None:
            raise self.fail_with
        if self.block:
            if not self._released.wait(10):
                raise ComfyError("fake job never interrupted")
            raise ComfyError("ComfyUI job failed: interrupted")
        return super().run(graph, timeout, progress)

    def on_step(self, step, steps):
        if step == self.pause_at:
            self.resume.wait(5)

    def download(self, image):
        self._record()
        if self.block_download:
            self._released.wait(10)
        return super().download(image)

    def interrupt(self):
        self.interrupts += 1
        self._released.set()

    def is_reachable(self):
        return self.reachable


class FakeKrita:
    def __init__(self, doc):
        self.doc = doc

    def activeDocument(self):
        return self.doc

    def __getattr__(self, name):  # action(), activeWindow(): the real Krita
        from krita import Krita
        return getattr(Krita.instance(), name)


class Recorder:
    """Wraps a callable, records its keyword arguments and delegates to it."""

    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def __call__(self, *args, **kwargs):
        self.calls.append({"args": [a for a in args if isinstance(a, (str, int, float, list, tuple))], **{
            k: v for k, v in kwargs.items() if k != "engine"}})
        return self.fn(*args, **kwargs)


def top_level(doc):
    """The top-level layer names without the image tag the panel adds (checked on its own)."""
    from krita_atelier.export_names import untag
    return [untag(n.name())[0] for n in doc.rootNode().childNodes() if n.type() != "selectionmask"]


def process_events_until(predicate, timeout_ms=3000):
    from PyQt5.QtCore import QElapsedTimer
    from PyQt5.QtWidgets import QApplication
    timer = QElapsedTimer()
    timer.start()
    while not predicate() and timer.elapsed() < timeout_ms:
        QApplication.processEvents()
    return predicate()


def buttons_enabled(panel):
    return {b.objectName(): b.isEnabled() for b in panel.action_buttons}


def make_panel(doc, engine, language="en", ops=None, enhancer=None, krita=None, llm_client=None,
               llm_starter=None, analyzer=None, thumbnail_renderer=None, server_starter=None,
               canvas_describer=None, server_startable=None, config_path=None, object_lister=None,
               photo_describer=None):
    from krita_atelier.ui.panel import AtelierPanel, default_operations
    return AtelierPanel(engine_factory=lambda **kwargs: engine,
                        operations=ops or default_operations(),
                        enhancer=enhancer, krita_instance=krita or (lambda: FakeKrita(doc)),
                        language=language, llm_client=llm_client or (lambda: FakeLlm()),
                        # never the real Ollama: a test panel that finds it down starts nothing
                        llm_starter=llm_starter or (lambda client=None: False), analyzer=analyzer,
                        thumbnail_renderer=thumbnail_renderer, server_starter=server_starter,
                        canvas_describer=canvas_describer, server_startable=server_startable,
                        config_path=config_path, object_lister=object_lister,
                        photo_describer=photo_describer)


class FakeLlm:
    """Local-model stand-in: answers the prompt JSON the enhancer expects, or fails like Ollama."""

    def __init__(self, reply=None, fail=False, status="down", model="gemma3:4b"):
        self.reply, self.fail, self.calls = reply, fail, []
        self.status_value, self.model = status, model

    def status(self):
        return self.status_value

    def available(self):
        return self.status_value == "ready"

    def chat(self, messages, json_mode=False, temperature=0.4):
        from krita_atelier.prompting.llm import LlmError
        self.calls.append(messages)
        if self.fail:
            raise LlmError("fake llm down")
        return self.reply or ('{"positive": "LLM POSITIVE a red apple", '
                              '"negative": "LLM NEGATIVE"}')


class KindLlm(FakeLlm):
    """Answers each preparation in its own shape: FLUX.2 Klein's instruction, SAM 3's concept,
    SDXL's prompt; `kinds` records which one each call asked for."""

    def __init__(self, instruction="turn it into a watercolour painting", concept="blue shirt"):
        super().__init__(status="ready")
        self.instruction, self.concept, self.kinds = instruction, concept, []

    def chat(self, messages, json_mode=False, temperature=0.4):
        self.calls.append(messages)
        system = messages[0]["content"]
        if '"instruction"' in system:
            self.kinds.append("klein")
            return json.dumps({"instruction": self.instruction})
        if '"concept"' in system:
            self.kinds.append("concept")
            return json.dumps({"concept": self.concept})
        self.kinds.append("sdxl")
        return '{"positive": "LLM POSITIVE a red apple", "negative": "LLM NEGATIVE"}'


def ref_red_path(out_dir):
    """A small red PNG in out_dir (written once)."""
    from PyQt5.QtGui import QColor, QImage
    path = os.path.join(out_dir, "dropped_red.png")
    if not os.path.exists(path):
        img = QImage(8, 8, QImage.Format_ARGB32)
        img.fill(QColor(200, 30, 35))
        img.save(path)
    return path


def build(out_dir):
    from types import SimpleNamespace

    from krita import Selection
    from PyQt5.QtCore import QTimer
    from PyQt5.QtGui import QColor, QImage
    from PyQt5.QtWidgets import QPushButton

    from krita_atelier.prompting.enhancer import enhance
    from krita_atelier.ui import i18n
    from krita_atelier.ui.panel import default_operations

    res = {"ok": True}
    doc = new_document("ui-it", 200, 160)
    kra = os.path.join(out_dir, "ui.kra")
    doc.saveAs(kra)
    doc.waitForDone()

    # Enhance in English: both fields filled, no notice.
    engine = PanelEngine()
    enhancer = Recorder(enhance)
    real_ops = default_operations()
    ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                             for k, v in vars(real_ops).items()})
    panel = make_panel(doc, engine, ops=ops, enhancer=enhancer)
    res["server_label"] = (process_events_until(lambda: "reachable" in panel.server_label.text()),
                           panel.server_label.text())
    offline_engine = PanelEngine(reachable=False)

    def start_comfy(client=None):
        offline_engine.reachable = True
        return True

    offline_panel = make_panel(doc, offline_engine, server_starter=start_comfy,
                               server_startable=lambda client: True)
    res["server_offline_ready"] = process_events_until(
        lambda: not offline_panel.server_start_button.isHidden())
    res["server_offline"] = {"label": offline_panel.server_label.text(),
                             "visible": not offline_panel.server_start_button.isHidden()}
    offline_panel.server_start_button.click()
    res["server_started_ready"] = process_events_until(
        lambda: "reachable" in offline_panel.server_label.text())
    res["server_started"] = {"label": offline_panel.server_label.text(),
                             "visible": not offline_panel.server_start_button.isHidden()}

    # A ComfyUI the plugin cannot start (external URL) never offers the button.
    remote_engine = PanelEngine(reachable=False)
    remote_panel = make_panel(doc, remote_engine, server_startable=lambda client: False)
    res["server_remote_ready"] = process_events_until(
        lambda: "not reachable" in remote_panel.server_label.text())
    res["server_remote"] = {"label": remote_panel.server_label.text(),
                            "visible": not remote_panel.server_start_button.isHidden()}

    panel.prompt_edit.setPlainText("a cat sleeping on a red sofa")
    panel.enhance_button.click()
    res["enhance_en"] = {"positive": panel.positive_edit.toPlainText(),
                         "negative": panel.negative_edit.toPlainText(),
                         "notice_hidden": panel.notice_label.isHidden(),
                         "editable": not panel.positive_edit.isReadOnly() and not panel.negative_edit.isReadOnly()}

    # Local LLM: enhanced off the GUI thread; the model answer wins, a failure falls back.
    llm = FakeLlm()
    lp = make_panel(doc, PanelEngine(), llm_client=lambda: llm)
    lp.prompt_edit.setPlainText("un gato naranja")
    lp.llm_toggle.setChecked(True)
    lp.enhance_button.click()
    res["llm_ready"] = process_events_until(lambda: "LLM POSITIVE" in lp.positive_edit.toPlainText())
    res["llm"] = {"positive": lp.positive_edit.toPlainText(),
                  "negative": lp.negative_edit.toPlainText(),
                  "notice_hidden": lp.notice_label.isHidden(),
                  "button": lp.enhance_button.isEnabled(), "result": lp.result_label.text(),
                  "calls": len(llm.calls)}
    down = FakeLlm(fail=True)
    dp = make_panel(doc, PanelEngine(), llm_client=lambda: down)
    dp.prompt_edit.setPlainText("un gato naranja")
    dp.llm_toggle.setChecked(True)
    dp.enhance_button.click()
    res["llm_fallback_ready"] = process_events_until(lambda: dp.positive_edit.toPlainText() != "")
    res["llm_fallback"] = {"positive": dp.positive_edit.toPlainText(),
                           "notice": dp.notice_label.text(),
                           "visible": not dp.notice_label.isHidden(),
                           "result": dp.result_label.text()}

    # Modifier texts: improved with the same engine and passed without double enhancement.
    mod_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                 for k, v in vars(real_ops).items()})
    improve_doc = new_document("improve-ui", 120, 80)
    ip = make_panel(improve_doc, PanelEngine(), ops=mod_ops, llm_client=lambda: llm)
    ip.replace_edit.setText("un jarrón azul")
    ip.llm_toggle.setChecked(True)
    ip.replace_improve_button.click()
    res["improve_ready"] = process_events_until(lambda: ip.replace_edit.text() == "LLM POSITIVE a red apple")
    sel = Selection()
    sel.select(20, 20, 30, 30, 255)
    improve_doc.setSelection(sel)
    ip.replace_button.click()
    call = mod_ops.replace.calls[-1]
    res["replace_improved"] = {"field": ip.replace_edit.text(),
                               "enhanced": getattr(call.get("enhanced"), "positive", None),
                               "error": ip.error_label.text()}
    improve_doc.setSelection(Selection())
    rp = make_panel(improve_doc, PanelEngine(), ops=mod_ops)
    rp.replace_edit.setText("un jarrón azul")
    rp.replace_improve_button.click()
    res["improve_rules"] = {"field": rp.replace_edit.text(), "result": rp.result_label.text()}

    # Typing Spanish and running the operation must translate/improve it without pressing Improve.
    auto_llm = FakeLlm(status="ready")
    auto = make_panel(improve_doc, PanelEngine(), ops=mod_ops, llm_client=lambda: auto_llm)
    process_events_until(lambda: auto.llm_toggle.isChecked())
    auto.llm_toggle.setChecked(True)
    auto.replace_edit.setText("un jarrón azul")
    improve_doc.setSelection(sel)
    calls = len(mod_ops.replace.calls)
    auto.replace_button.click()
    res["auto_translation_shown"] = process_events_until(lambda: not auto.translation_box.isHidden())
    res["auto_translation"] = {"original": auto.translation_original.text(),
                               "translation": auto.translation_text.text(),
                               "calls": len(mod_ops.replace.calls) - calls}
    auto.use_translation_button.click()
    res["auto_ready"] = len(mod_ops.replace.calls) > calls
    call = mod_ops.replace.calls[-1]
    res["auto_replace"] = {"field": auto.replace_edit.text(),
                           "enhanced": getattr(call.get("enhanced"), "positive", None),
                           "error": auto.error_label.text(), "job": auto.job_label.text()}
    calls = len(mod_ops.replace.calls)
    auto.replace_button.click()  # already confirmed once: no second prompt
    res["translation_once"] = {"box_hidden": auto.translation_box.isHidden(),
                               "calls": len(mod_ops.replace.calls) - calls}
    auto.replace_edit.setText("otro jarrón azul")
    improve_doc.setSelection(sel)
    calls = len(mod_ops.replace.calls)
    auto.replace_button.click()
    process_events_until(lambda: not auto.translation_box.isHidden())
    auto.edit_translation_button.click()
    res["translation_edit"] = {"box_hidden": auto.translation_box.isHidden(),
                               "calls": len(mod_ops.replace.calls) - calls,
                               "field": auto.replace_edit.text()}
    improve_doc.setSelection(sel)
    auto.modify_edit.setText("hacerlo dorado")
    calls = len(mod_ops.modify.calls)
    auto.modify_button.click()
    process_events_until(lambda: not auto.translation_box.isHidden())
    auto.use_translation_button.click()
    res["auto_modify_ready"] = len(mod_ops.modify.calls) > calls
    call = mod_ops.modify.calls[-1]
    res["auto_modify"] = {"field": auto.modify_edit.text(),
                          "enhanced": getattr(call.get("enhanced"), "positive", None),
                          "error": auto.error_label.text()}
    improve_doc.setSelection(sel)
    auto.object_edit.setText("un hurón pequeño")
    calls = len(mod_ops.add_object.calls)
    auto.add_object_button.click()
    process_events_until(lambda: not auto.translation_box.isHidden())
    auto.use_translation_button.click()
    res["auto_add_ready"] = len(mod_ops.add_object.calls) > calls
    call = mod_ops.add_object.calls[-1]
    res["auto_add"] = {"field": auto.object_edit.text(),
                       "enhanced": getattr(call.get("enhanced"), "positive", None),
                       "error": auto.error_label.text()}
    improve_doc.setSelection(Selection())

    # Feedback from the click: a missing mark is said before translating; while the model works the
    # progress shows it; the confirmation sits under the tabs and Cancel drops it.
    prep_llm = FakeLlm(status="ready")
    prep = make_panel(improve_doc, PanelEngine(), ops=mod_ops, llm_client=lambda: prep_llm)
    process_events_until(lambda: prep.llm_toggle.isChecked())
    prep.replace_edit.setText("una lámpara verde")
    llm_calls, calls = len(prep_llm.calls), len(mod_ops.replace.calls)
    prep.replace_button.click()
    res["prep_no_mark"] = {"error": prep.error_label.text(), "llm": len(prep_llm.calls) - llm_calls,
                           "box_hidden": prep.translation_box.isHidden(),
                           "buttons": all(b.isEnabled() for b in prep.action_buttons)}
    improve_doc.setSelection(sel)
    prep.replace_button.click()
    res["prep_running"] = {"bar": not prep.progress_bar.isHidden(), "label": prep.progress_label.text(),
                           "cancel": prep.cancel_button.isEnabled(), "job": prep.job_label.text()}
    process_events_until(lambda: not prep.translation_box.isHidden())
    res["prep_confirm"] = {"label": prep.progress_label.text(), "job": prep.job_label.text(),
                           "bar_busy": not prep.progress_bar.isHidden() and prep.progress_bar.maximum() == 0,
                           "notice": not prep.notice_label.isHidden(),
                           "below_tabs": not prep.wide and prep._side.isAncestorOf(prep.translation_box)
                           and prep._body.indexOf(prep._side) > prep._body.indexOf(prep.tabs),
                           "cancel": prep.cancel_button.isEnabled()}
    prep.cancel_button.click()
    res["prep_cancelled"] = {"box_hidden": prep.translation_box.isHidden(),
                             "bar_hidden": prep.progress_bar.isHidden(),
                             "buttons": all(b.isEnabled() for b in prep.action_buttons),
                             "calls": len(mod_ops.replace.calls) - calls,
                             "job": prep.job_label.text()}
    prep.mark_buttons["replace"].click()
    res["prep_mark_replace"] = prep.result_label.text()
    improve_doc.setSelection(Selection())

    rules_auto = make_panel(improve_doc, PanelEngine(), ops=mod_ops)
    rules_auto.replace_edit.setText("un jarrón azul")
    improve_doc.setSelection(sel)
    calls = len(mod_ops.replace.calls)
    rules_auto.replace_button.click()
    res["rules_no_translation_box"] = rules_auto.translation_box.isHidden()
    call = mod_ops.replace.calls[-1]
    res["auto_rules"] = {"field": rules_auto.replace_edit.text(),
                         "enhanced": getattr(call.get("enhanced"), "positive", None),
                         "notice": rules_auto.notice_label.text(),
                         "visible": not rules_auto.notice_label.isHidden()}
    improve_doc.setSelection(Selection())
    improve_doc.close()

    # Local model status, the start button, and automatic translation before Generate.
    llm_doc = new_document("llm-ui", 160, 120)
    ready = FakeLlm(status="ready")
    state_panel = make_panel(llm_doc, PanelEngine(), llm_client=lambda: ready)
    res["llm_state_ready"] = process_events_until(lambda: state_panel.llm_toggle.isChecked())
    res["llm_ready"] = {"checked": state_panel.llm_toggle.isChecked(),
                        "label": state_panel.llm_label.text(),
                        "start_visible": not state_panel.llm_start_button.isHidden()}
    state_panel.llm_toggle.setChecked(False)  # the user turns it off
    state_panel.check_server()
    process_events_until(lambda: False, timeout_ms=300)
    res["llm_uncheck_kept"] = not state_panel.llm_toggle.isChecked()
    down = FakeLlm(status="down")

    def starter(client=None):
        client.status_value = "ready"
        return True

    manual_path = os.path.join(out_dir, "manual-llm.json")
    with open(manual_path, "w") as handle:
        json.dump({"start_llm": False}, handle)
    down_panel = make_panel(llm_doc, PanelEngine(), llm_client=lambda: down, llm_starter=starter,
                            config_path=manual_path)
    res["llm_down_ready"] = process_events_until(lambda: not down_panel.llm_start_button.isHidden())
    res["llm_down"] = {"checked": down_panel.llm_toggle.isChecked(),
                       "enabled": down_panel.llm_toggle.isEnabled(),
                       "label": down_panel.llm_label.text(),
                       "start_visible": not down_panel.llm_start_button.isHidden()}
    down_panel.llm_start_button.click()
    res["llm_started_ready"] = process_events_until(lambda: down_panel.llm_toggle.isChecked())
    res["llm_started"] = {"label": down_panel.llm_label.text(),
                          "checked": down_panel.llm_toggle.isChecked()}

    # With "Start the local model with Krita" on (the default) a panel that finds Ollama down
    # starts it once, then turns the model on.
    sleeping = FakeLlm(status="down")
    auto_calls = []

    def auto_starter(client=None):
        auto_calls.append(client)
        client.status_value = "ready"
        return True

    auto_panel = make_panel(llm_doc, PanelEngine(), llm_client=lambda: sleeping,
                            llm_starter=auto_starter)
    res["llm_auto_ready"] = process_events_until(lambda: auto_panel.llm_toggle.isChecked())
    auto_panel.check_server()
    process_events_until(lambda: False, timeout_ms=300)
    res["llm_auto"] = {"calls": len(auto_calls), "label": auto_panel.llm_label.text(),
                       "checked": auto_panel.llm_toggle.isChecked(),
                       "start_visible": not auto_panel.llm_start_button.isHidden()}
    failing_calls = []
    stuck = FakeLlm(status="down")
    fail_panel = make_panel(llm_doc, PanelEngine(), llm_client=lambda: stuck,
                            llm_starter=lambda client=None: failing_calls.append(1) or False)
    process_events_until(lambda: bool(failing_calls))
    process_events_until(lambda: False, timeout_ms=300)
    res["llm_auto_failed"] = {"calls": len(failing_calls), "label": fail_panel.llm_label.text(),
                              "start_visible": not fail_panel.llm_start_button.isHidden()}

    gen_llm = FakeLlm(status="ready")
    gen_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                 for k, v in vars(real_ops).items()})
    gp = make_panel(llm_doc, PanelEngine(), ops=gen_ops, llm_client=lambda: gen_llm)
    res["gen_llm_ready"] = process_events_until(lambda: gp.llm_toggle.isChecked())
    gp.prompt_edit.setPlainText("un gato naranja")
    calls = len(gen_ops.generate.calls)
    gp.generate_button.click()
    res["gen_translation_shown"] = process_events_until(lambda: not gp.translation_box.isHidden())
    gp.use_translation_button.click()
    res["gen_ready"] = len(gen_ops.generate.calls) > calls
    call = gen_ops.generate.calls[-1]
    res["generate_translated"] = {"field": gp.positive_edit.toPlainText(),
                                  "enhanced": getattr(call.get("enhanced"), "positive", None),
                                  "error": gp.error_label.text(), "job": gp.job_label.text()}
    llm_doc.close()

    # Creative interview: analyze two references, answer the questions, apply the answers.
    from krita_atelier.vision.analyze import ReferenceAnalysis, normalize
    interview_calls = []

    def fake_analyzer(paths, client=None):
        interview_calls.append(list(paths))
        return [ReferenceAnalysis(normalize({"subjects": ["woman"],
                                             "faces": [{"description": "front-facing woman"}],
                                             "palette": ["#aa1122"]}), paths[0]),
                ReferenceAnalysis(normalize({"subjects": ["cafe"],
                                             "objects": [{"name": "cup"}],
                                             "background": "cafe interior"}), paths[1])]

    interview_doc = new_document("interview-ui", 120, 80)
    interview_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                       for k, v in vars(real_ops).items()})
    iv = make_panel(interview_doc, PanelEngine(), ops=interview_ops, analyzer=fake_analyzer)
    iv.analyze_button.click()
    res["interview_no_refs"] = iv.error_label.text()
    for name in ("face.png", "cafe.png"):
        iv.add_reference(os.path.join(out_dir, name))
    iv.analyze_button.click()
    res["interview_ready"] = process_events_until(lambda: bool(iv._interview_questions))
    res["interview_questions"] = [[q.key, q.kind] for q in iv._interview_questions]
    checklist = next(q for q in iv._interview_questions if q.kind == "checklist")
    iv._interview_widgets[checklist.key]["faces"].setChecked(False)
    iv.apply_interview_button.click()
    iv.prompt_edit.setPlainText("a woman in a red dress")
    iv.generate_button.click()
    call = interview_ops.generate.calls[-1]
    res["interview"] = {"section": iv._interview_section,
                        "colour": iv.colour_combo.currentData(),
                        "finishing": [k for k, c in iv.finish_checks.items() if c.isChecked()],
                        "summary": iv.interview_summary.text(),
                        "calls": interview_calls,
                        "generate_analysis": call.get("analysis"),
                        "generate_interview": call.get("interview")}
    interview_doc.close()

    # Technique examples: the grid fills from the injected renderer.
    def fake_renderer(subject, technique_ids, engine, settings=None, cache_dir=None, steps=12,
                      size=384, references=()):
        made = {}
        for key in technique_ids:
            path = os.path.join(out_dir, f"thumb-{key}.png")
            image = QImage(32, 24, QImage.Format_ARGB32)
            image.fill(QColor(120, 40, 40))
            image.save(path)
            made[key] = path
        return made

    examples_doc = new_document("examples-ui", 120, 80)
    ex = make_panel(examples_doc, PanelEngine(), thumbnail_renderer=fake_renderer)
    ex.catalog_picker.choose("oil_impasto")
    ex.catalog_picker.choose("watercolor")  # Klein keeps only one of them: not offered
    res["style_clash"] = {"chosen": [i for i, _ in ex.catalog_picker.chosen()],
                          "shown": not ex.catalog_picker.clash_label.isHidden(),
                          "text": ex.catalog_picker.clash_label.text()}
    ex.catalog_picker.choose("chiaroscuro")
    res["style_clash"]["after"] = [[i for i, _ in ex.catalog_picker.chosen()],
                                   not ex.catalog_picker.clash_label.isHidden()]
    ex.prompt_edit.setPlainText("a woman in a red dress")
    ex.examples_button.click()
    res["examples_ready"] = process_events_until(lambda: ex.examples_button.isEnabled())
    pixmaps, labels = [], []
    for key in ("oil_impasto", "chiaroscuro"):
        label = ex.thumbnail_grid.label_for(key)
        labels.append(label is not None)
        pixmap = label.pixmap() if label is not None else None
        pixmaps.append(bool(pixmap) and not pixmap.isNull())
    res["examples"] = {"labels": labels, "pixmaps": pixmaps,
                       "results": sorted(ex.thumbnail_grid.results()),
                       "result": ex.result_label.text(), "buttons": buttons_enabled(ex)}
    examples_doc.close()

    # Expand canvas uses the same prompt path as the modifiers.
    from krita_atelier.operations.expand_canvas import CONTEXT_PROMPT

    def expand_panel(llm_client=None):
        document = new_document("expand-ui", 120, 80)
        widget = make_panel(document, PanelEngine(), llm_client=llm_client)
        widget.expand_spins["right"].setValue(40)
        return document, widget

    expand_doc, expand_llm_panel = expand_panel(lambda: FakeLlm(status="ready"))
    process_events_until(lambda: expand_llm_panel.llm_toggle.isChecked())
    expand_llm_panel.expand_edit.setText("un gato en una mesa")
    graphs = len(expand_llm_panel._engine.graphs)
    expand_llm_panel.expand_button.click()
    res["expand_translation_shown"] = process_events_until(
        lambda: not expand_llm_panel.translation_box.isHidden())
    expand_llm_panel.use_translation_button.click()
    res["expand_llm_ready"] = len(expand_llm_panel._engine.graphs) > graphs
    res["expand_llm"] = {"prompts": expand_llm_panel._engine.graphs[graphs]["prompts"],
                         "canvas": [expand_doc.width(), expand_doc.height()],
                         "error": expand_llm_panel.error_label.text()}
    expand_doc.close()

    rules_doc, expand_rules_panel = expand_panel()
    expand_rules_panel.expand_edit.setText("un gato en una mesa")
    graphs = len(expand_rules_panel._engine.graphs)
    expand_rules_panel.expand_button.click()
    res["expand_rules"] = {"prompts": expand_rules_panel._engine.graphs[graphs]["prompts"],
                           "notice": expand_rules_panel.notice_label.text(),
                           "visible": not expand_rules_panel.notice_label.isHidden()}
    rules_doc.close()

    empty_doc, expand_empty_panel = expand_panel()
    graphs = len(expand_empty_panel._engine.graphs)
    expand_empty_panel.expand_button.click()
    res["expand_empty"] = {"prompts": expand_empty_panel._engine.graphs[graphs]["prompts"],
                           "context": CONTEXT_PROMPT}
    empty_doc.close()

    # Colour, finishing, subject and technique mixing from the docker.
    finish_doc = new_document("finish-ui", 200, 160)
    finish_doc.saveAs(os.path.join(out_dir, "finish.kra"))
    finish_doc.waitForDone()
    def _mask_px(mask):  # inside the left-top selection, then far outside it
        return None if mask is None else [mask.pixelColor(20, 20).red(), mask.pixelColor(170, 140).red()]

    class MixRecorder:
        def __init__(self, fn):
            self.fn, self.calls = fn, []

        def __call__(self, *args, **kwargs):
            self.calls.append({"regions": [choice.region for choice in args[2]],
                               "masks": sorted(kwargs.get("masks", {})),
                               "source": kwargs.get("source"), "strength": kwargs.get("strength"),
                               "prompt": args[1], "fidelity": kwargs.get("fidelity"),
                               "subject_px": _mask_px(kwargs.get("masks", {}).get("subject"))})
            return self.fn(*args, **kwargs)

    finish_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                    for k, v in vars(real_ops).items()})
    finish_ops.mix = MixRecorder(real_ops.mix)
    finish_engine = PanelEngine()
    fp = make_panel(finish_doc, finish_engine, ops=finish_ops)
    res["estimate"] = fp.estimate_label.text()
    fp.colour_combo.setCurrentIndex(fp.colour_combo.findData("bw"))
    fp.colour_button.click()
    res["colour_bw"] = {"layers": top_level(finish_doc), "result": fp.result_label.text(),
                        "error": fp.error_label.text()}
    fp.colour_combo.setCurrentIndex(fp.colour_combo.findData("per_object"))
    fp.colour_button.click()
    res["colour_no_subject"] = fp.error_label.text()
    fp.finish_checks["focus"].setChecked(True)
    fp.finish_button.click()
    res["finish_no_subject"] = fp.error_label.text()
    fp.finish_checks["focus"].setChecked(False)
    fp.finish_button.click()
    res["finish_none"] = fp.error_label.text()
    fp.subject_edit.setText("cat")
    fp.find_subject_button.click()
    res["subject"] = {"label": fp.subject_label.text(), "mask": fp._subject_mask is not None,
                      "result": fp.result_label.text(), "error": fp.error_label.text()}
    fp.colour_button.click()
    res["colour_per_object"] = {"layers": top_level(finish_doc), "error": fp.error_label.text()}
    strength_off = fp.finish_strengths["vignette"].isEnabled()  # no effect, no strength
    for key in ("tone", "vignette", "focus"):
        fp.finish_checks[key].setChecked(True)
    fp.finish_strengths["vignette"].setValue(150)
    finish_jobs = []
    real_set_busy = fp._set_busy
    fp._set_busy = lambda engine, name=None: (
        finish_jobs.append(name) if engine is not None else None, real_set_busy(engine, name))[1]
    fp.finish_button.click()
    process_events_until(lambda: fp._job is None)
    fp._set_busy = real_set_busy
    res["finishing"] = {"layers": top_level(finish_doc), "error": fp.error_label.text(),
                        "result": fp.result_label.text(), "jobs": finish_jobs,
                        "job_label": fp.job_label.text(), "strength_off": strength_off,
                        "strength_on": fp.finish_strengths["vignette"].isEnabled(),
                        "vignette_opacity": next(
                            node.opacity() for node in finish_doc.rootNode().childNodes()
                            if node.name().startswith("Atelier vignette"))}
    fp.finish_strengths["vignette"].setValue(100)
    # Depth of field: by the subject alone without DA3 on the server, by DA3's depth with it
    for key in ("tone", "vignette", "focus"):
        fp.finish_checks[key].setChecked(False)
    fp.finish_checks["depth_of_field"].setChecked(True)
    depth_calls = []
    finish_ops.depth_area = lambda doc, mask, engine=None, settings=None: (
        depth_calls.append(mask.width()), bytes(doc.width() * doc.height()))[1]
    fp.finish_button.click()
    process_events_until(lambda: fp._job is None)
    res["dof_plain"] = {"layers": top_level(finish_doc), "error": fp.error_label.text(),
                        "result": fp.result_label.text(), "depth_calls": len(depth_calls)}
    finish_engine.depth3 = ["depth_anything_3_small.safetensors"]
    fp.finish_button.click()
    process_events_until(lambda: fp._job is None)
    res["dof_da3"] = {"layers": top_level(finish_doc), "error": fp.error_label.text(),
                      "result": fp.result_label.text(), "depth_calls": depth_calls}
    finish_engine.depth3 = []
    fp.finish_checks["depth_of_field"].setChecked(False)
    fp.catalog_picker.choose("oil_impasto")
    fp.catalog_picker.choose("chiaroscuro")
    fp.colour_combo.setCurrentIndex(fp.colour_combo.findData("sepia"))
    fp.finish_checks["grain"].setChecked(True)
    res["confirm"] = fp.confirm_label.text()
    fp.mix_button.click()  # no description and the local model off: ask for one, run nothing
    res["mix_needs_description"] = {"error": fp.error_label.text(), "calls": len(finish_ops.mix.calls)}
    fp.technique_description_edit.setText("a woman in a red dress")
    fp.mix_regions_check.setChecked(True)
    fp.technique_strength.setValue(0.4)
    fp.mix_button.click()
    mix_call = finish_ops.mix.calls[-1]
    res["mix"] = {"layers": top_level(finish_doc), "error": fp.error_label.text(),
                  "result": fp.result_label.text(), "job": fp.job_label.text(),
                  "buttons": buttons_enabled(fp), "regions": mix_call["regions"],
                  "masks": mix_call["masks"], "source": mix_call["source"],
                  "strength": mix_call["strength"], "prompt": mix_call["prompt"]}
    region_selection = Selection()  # the user's own subject: a selection (or Detect's)
    region_selection.select(0, 0, 60, 60, 255)
    finish_doc.setSelection(region_selection)
    fp.mix_button.click()
    res["mix_selection"] = {"subject": finish_ops.mix.calls[-1]["subject_px"],
                            "found_subject": mix_call["subject_px"], "error": fp.error_label.text()}
    fp.catalog_picker.unchoose("chiaroscuro")  # one technique: only the selection, the rest kept
    fp.mix_button.click()
    res["mix_selection"]["one"] = {"regions": finish_ops.mix.calls[-1]["regions"],
                                   "error": fp.error_label.text()}
    finish_doc.setSelection(Selection())
    rp = make_panel(finish_doc, PanelEngine(), ops=finish_ops)  # no selection, no subject found
    rp.mix_regions_check.setChecked(True)  # per region, two media paint two places: no clash
    rp.catalog_picker.choose("oil_impasto")
    rp.catalog_picker.choose("watercolor")
    res["style_clash_regions"] = [i for i, _ in rp.catalog_picker.chosen()]
    rp.mix_regions_check.setChecked(False)  # Per region off afterwards: the run says so
    calls = len(finish_ops.mix.calls)
    rp.technique_description_edit.setText("a woman in a red dress")
    rp.mix_button.click()
    res["style_clash_run"] = {"error": rp.error_label.text(),
                              "calls": len(finish_ops.mix.calls) - calls}
    rp.mix_regions_check.setChecked(True)
    rp.technique_description_edit.setText("a woman in a red dress")
    calls = len(finish_ops.mix.calls)
    rp.mix_button.click()
    res["mix_selection"]["missing"] = {"error": rp.error_label.text(),
                                       "calls": len(finish_ops.mix.calls) - calls}
    finish_doc.close()

    # The description is written on request (Describe), never on Apply; the chosen techniques are
    # described with their share of the image.
    described_doc = new_document("described-ui", 120, 80)
    seen = []

    def describer(png, client):
        seen.append(png[:8])
        return "a cat and a dog playing cards"
    described_ops = SimpleNamespace(**vars(real_ops))
    described_ops.mix = MixRecorder(real_ops.mix)
    dp = make_panel(described_doc, PanelEngine(), ops=described_ops,
                    llm_client=lambda: FakeLlm(status="ready"), canvas_describer=describer)
    process_events_until(lambda: dp.llm_toggle.isChecked())
    dp.catalog_picker.choose("vincent_van_gogh", 0.7)
    dp.catalog_picker.choose("watercolor", 0.3)
    res["technique_summary"] = dp.technique_summary.text()
    picker = dp.catalog_picker
    picker.search_edit.setText("van gogh")  # the browse tree shows the mark on the painters

    def tree_item(item_id):
        for i in range(picker.tree.topLevelItemCount()):
            item = picker.tree.topLevelItem(i)
            if item.data(0, 0x0100) == item_id:  # Qt.UserRole, the picker's ID_ROLE
                return {"text": item.text(0), "tip": item.toolTip(0)}
        return None
    from PyQt5.QtWidgets import QLabel as _QLabel
    res["painting_mark"] = {
        "gogh": tree_item("vincent_van_gogh"),
        "legend": picker.painting_legend.text(), "legend_shown": not picker.painting_legend.isHidden(),
        "chosen": [(label.text(), label.toolTip())
                   for row, _spin in picker._rows.values() for label in row.findChildren(_QLabel)]}
    picker.search_edit.setText("agnes martin")
    res["painting_mark"]["agnes"] = tree_item("agnes_martin")
    picker.search_edit.setText("")
    dp.mix_button.click()  # empty description, no ControlNet: asks for one, describes nothing
    res["mix_not_described"] = {"error": dp.error_label.text(), "described": len(seen),
                                "calls": len(described_ops.mix.calls)}
    dp.describe_button.click()
    res["describe_running"] = {"label": dp.progress_label.text(), "bar": not dp.progress_bar.isHidden(),
                               "job": dp.job_label.text()}
    res["describe_ready"] = process_events_until(lambda: bool(dp.technique_description_edit.text()))
    res["mix_described"] = {"field": dp.technique_description_edit.text(),
                            "result": dp.result_label.text(), "calls": len(described_ops.mix.calls),
                            "png": [bytes(head) == b"\x89PNG\r\n\x1a\n" for head in seen],
                            "bar_hidden": dp.progress_bar.isHidden(),
                            "default_strength": dp.technique_strength.value()}
    dp.mix_button.click()
    res["mix_after_describe"] = process_events_until(lambda: len(described_ops.mix.calls) == 1)
    res["mix_without_controlnet"] = described_ops.mix.calls[-1].get("fidelity") if described_ops.mix.calls else "none"
    res["mix_described"]["prompt"] = described_ops.mix.calls[-1]["prompt"] if described_ops.mix.calls else None
    res["mix_described"]["error"] = dp.error_label.text()
    off = make_panel(described_doc, PanelEngine(), ops=described_ops, canvas_describer=describer)
    off.describe_button.click()
    res["describe_needs_model"] = off.error_label.text()
    described_doc.close()

    blank_doc = new_document("blank-ui", 64, 48)
    for node in blank_doc.rootNode().childNodes():
        node.remove()
    bp = make_panel(blank_doc, PanelEngine())
    bp.mix_button.click()
    res["mix_no_techniques"] = bp.error_label.text()
    bp.catalog_picker.choose("watercolor")
    bp.technique_description_edit.setText("anything")
    bp.mix_button.click()
    res["mix_blank"] = {"error": bp.error_label.text(), "graphs": len(bp._engine.graphs),
                        "layers": top_level(blank_doc)}
    blank_doc.close()

    # One tab per operation; the chosen painters and styles reach generation only on request.
    res["tabs"] = [panel.tabs.tabText(i) for i in range(panel.tabs.count())]
    res["sections"] = {}
    for i in range(panel.tabs.count()):
        inner = panel.group_tabs.get(panel.group_keys[i])
        res["sections"][panel.group_keys[i]] = (
            [inner.tabText(j) for j in range(inner.count())] if inner is not None else None)
    shown = {}
    for key in panel.tab_pages:
        panel.show_tab(key)
        shown[key] = [panel._current_tab(), panel.tabs.currentIndex()]
    res["show_tab"] = shown
    panel.show_tab("create")
    res["tab_buttons"] = {key: [b.objectName() for b in panel.tab_pages[key].findChildren(QPushButton)]
                          for key in panel.tab_pages}
    panel.catalog_picker.choose("oil_impasto", 0.7)
    panel.catalog_picker.choose("sfumato", 1.0)
    panel.enhance_button.click()
    res["enhance_without_use"] = enhancer.calls[-1]["args"][1:]
    res["create_defaults"] = {"photo": panel.photo_radio.isChecked(),
                              "use_enabled": panel.use_techniques_check.isEnabled()}
    panel.painting_radio.setChecked(True)
    res["create_painting_use_enabled"] = panel.use_techniques_check.isEnabled()
    panel.enhance_button.click()
    res["enhance_painting_plain"] = enhancer.calls[-1]["args"][1:]
    panel.use_techniques_check.setChecked(True)
    panel.enhance_button.click()
    call = enhancer.calls[-1]
    res["enhance_painting"] = {"args": call["args"], "positive": panel.positive_edit.toPlainText()}
    # Painter/style picker: search, menu modes, chosen items reach the enhancer.
    panel.catalog_picker.unchoose("oil_impasto")
    panel.catalog_picker.unchoose("sfumato")
    picker = panel.catalog_picker
    picker.search_edit.setText("tauromancia")
    res["picker_search_first"] = picker.visible_ids()[:1]
    picker.tree.setCurrentItem(picker.tree.topLevelItem(0))
    picker.add_button.click()
    picker.search_edit.setText("")
    res["picker_style_mode_has_surrealism"] = "surrealism" in picker.visible_ids()
    picker.set_mode("painter")
    res["picker_painter_mode_has_matta"] = "roberto_matta" in picker.visible_ids()
    picker.set_mode("popular")
    res["picker_popular"] = {"tabs": [picker.mode_tabs.tabText(i)
                                      for i in range(picker.mode_tabs.count())],
                             "has_minecraft": "minecraft" in picker.visible_ids(),
                             "first_expanded": picker.tree.topLevelItem(0).isExpanded()}
    before = picker.chosen()
    picker.tree.setCurrentItem(picker.tree.topLevelItem(0))
    picker.add_button.click()  # a group heading is not chosen
    res["picker_popular"]["heading_chosen"] = picker.chosen() == before
    res["picker_popular"]["heading_example"] = picker.example_label.isVisible()
    picker.tree.setCurrentItem(picker.tree.topLevelItem(0).child(0))
    res["picker_popular"]["style_example"] = [picker.example_label.isVisibleTo(picker),
                                              not picker.example_label.pixmap().isNull()]
    picker.set_mode("style")
    picker.set_mode("painter")
    picker.choose("salvador_dali", 0.8)
    panel.enhance_button.click()
    res["picker_enhance"] = {"techniques": enhancer.calls[-1]["args"][2],
                             "positive": panel.positive_edit.toPlainText()}
    picker.unchoose("salvador_dali")
    picker.unchoose("pablo_picasso:tauromaquia")
    res["picker_cleared"] = picker.chosen()

    panel.photo_radio.setChecked(True)
    res["photo_without_techniques"] = [panel._style(), panel._techniques()]
    panel.use_techniques_check.setChecked(False)

    # References: add two, remove the first, change the weight of the other; Generate.
    refs = []
    for name in ("face.png", "style.png"):
        path = os.path.join(out_dir, name)
        img = QImage(16, 16, QImage.Format_ARGB32)
        img.fill(QColor(1, 2, 3))
        img.save(path)
        refs.append(path)
        panel.add_reference(path)
    res["reference_default_weights"] = [w for _, w in panel.reference_rows()]
    panel.reference_widgets[0][2].click()  # remove button of face.png
    panel.reference_widgets[0][1].setValue(0.4)
    panel.seed_edit.setText("11")
    panel.prompt_edit.setPlainText("a quiet harbour at dawn")
    before = snapshot(doc)
    panel.generate_button.click()
    gen = ops.generate.calls[-1]
    res["generate"] = {"references": [[os.path.basename(p), w] for p, w in gen["references"]],
                       "seed": gen["seed"], "style": gen["style"], "top_level": top_level(doc),
                       "result": panel.result_label.text(), "error": panel.error_label.text(),
                       "job": panel.job_label.text(), "buttons": buttons_enabled(panel),
                       "cancel_enabled": panel.cancel_button.isEnabled(),
                       "engine_on_main_thread": engine.call_threads,
                       "existing_unchanged": all(snapshot(doc)[k] == v for k, v in before.items())}

    # Remove without a selection: message and nothing changes.
    graphs, before = len(engine.graphs), snapshot(doc)
    panel.remove_button.click()
    res["remove_no_selection"] = {"error": panel.error_label.text(), "graphs": len(engine.graphs) - graphs,
                                  "unchanged": snapshot(doc) == before, "top_level": top_level(doc)}
    panel.object_edit.setText("a small ferret")
    panel.add_object_button.click()
    res["add_no_selection"] = {"error": panel.error_label.text(), "graphs": len(engine.graphs) - graphs}

    # With a selection: remove, then add object placed from the selection.
    sel = Selection()
    sel.select(60, 50, 40, 30, 255)
    doc.setSelection(sel)
    panel.remove_button.click()
    res["remove"] = {"top_level": top_level(doc), "error": panel.error_label.text(),
                     "selection_used_up": doc.selection() is None}
    doc.setSelection(sel)  # Remove used the selection up: select again for Add object
    panel.light_combo.setCurrentIndex(panel.light_combo.findData("right"))
    res["add_scale_default"] = panel.add_scale_check.isChecked()
    panel.add_scale_check.setChecked(False)  # as tall as the mark
    panel.add_object_button.click()
    add = ops.add_object.calls[-1]
    res["add_object"] = {"top_level": top_level(doc), "error": panel.error_label.text(),
                         "call": {k: add[k] for k in ("feet_x", "feet_y", "height", "light_from")},
                         "prompt": add["args"]}
    # Size from the scene: the fake SAM finds a person, a car, a door, a bus and a bicycle in the
    # middle box of the picture; a person is 1.7 m
    panel.add_scale_check.setChecked(True)
    panel.object_edit.setText("a woman")
    scene_calls = len(ops.scene_scale.calls)
    panel.add_object_button.click()
    add = ops.add_object.calls[-1]
    res["add_scaled"] = {"error": panel.error_label.text(), "height": add["height"],
                         "feet_y": add["feet_y"], "measured": len(ops.scene_scale.calls) - scene_calls,
                         "result": panel.result_label.text()}
    # unknown to the table, with the local model off: the mark's height, and it says so
    panel.object_edit.setText("a silver robot")
    panel.add_object_button.click()
    add = ops.add_object.calls[-1]
    res["add_scaled_unknown"] = {"height": add["height"], "error": panel.error_label.text(),
                                 "result": panel.result_label.text(),
                                 "llm": panel.llm_toggle.isChecked()}
    panel.add_scale_check.setChecked(False)
    doc.setSelection(Selection())

    # Expand and upscale.
    panel.prompt_edit.setPlainText("")
    panel.expand_spins["right"].setValue(40)
    panel.expand_button.click()
    res["expand"] = {"canvas": [doc.width(), doc.height()], "top": top_level(doc)[-1],
                     "error": panel.error_label.text()}
    panel.expand_spins["right"].setValue(0)
    panel.expand_button.click()
    res["expand_zero"] = {"error": panel.error_label.text(), "canvas": [doc.width(), doc.height()]}
    panel.upscale2_button.click()
    res["upscale"] = {"canvas": [doc.width(), doc.height()], "top": top_level(doc)[-1],
                      "error": panel.error_label.text(), "factor": ops.upscale.calls[-1]["args"],
                      "clean": ops.upscale.calls[-1].get("clean"),
                      "clean_box": [panel.upscale_clean_check.text(),
                                    panel.upscale_clean_check.isChecked()]}

    # Errors as text, buttons re-enabled.
    panel.prompt_edit.setPlainText("a red apple")
    panel.seed_edit.setText("abc")
    panel.generate_button.click()
    res["invalid_seed"] = panel.error_label.text()
    panel.seed_edit.setText("")
    from krita_atelier.comfyui.client import ComfyError
    engine.fail_with = ComfyError("ComfyUI not reachable at http://127.0.0.1:8188: refused")
    layers = top_level(doc)
    panel.generate_button.click()
    res["comfy_error"] = {"error": panel.error_label.text(), "tooltip": panel.error_label.toolTip(),
                          "job": panel.job_label.text(),
                          "buttons": buttons_enabled(panel), "layers_unchanged": top_level(doc) == layers}
    engine.fail_with = None
    panel.seed_edit.setText("abc")
    panel.generate_button.click()  # a later message has no stale technical detail
    res["comfy_error"]["tooltip_after"] = panel.error_label.toolTip()
    panel.seed_edit.setText("")

    # Cancel while a job runs: the GUI keeps processing events (the timer fires mid-job).
    engine.block = True
    during = {}

    def press_cancel():
        during["buttons"] = buttons_enabled(panel)
        during["cancel_enabled"] = panel.cancel_button.isEnabled()
        during["job"] = panel.job_label.text()
        panel.cancel_button.click()

    QTimer.singleShot(300, press_cancel)
    panel.generate_button.click()
    engine.block = False
    res["cancel"] = {"during": during, "interrupts": engine.interrupts, "error": panel.error_label.text(),
                     "job": panel.job_label.text(), "buttons": buttons_enabled(panel),
                     "cancel_enabled": panel.cancel_button.isEnabled(), "layers_unchanged": top_level(doc) == layers}

    # Cancel during the last engine call (the download): no layer and no recipe may be committed.
    dl_engine = PanelEngine()
    dl_engine.block_download = True
    dl = make_panel(doc, dl_engine)
    dl.prompt_edit.setPlainText("a red apple")
    before = top_level(doc)
    from krita_atelier import export_names as _rn
    recipe_dir = str(_rn.recipe_folder(doc.fileName(), _rn.pictures_dir()))
    recipes_before = sorted(os.listdir(recipe_dir)) if os.path.isdir(recipe_dir) else []
    QTimer.singleShot(300, dl.cancel_button.click)
    dl.generate_button.click()
    recipes_after = sorted(os.listdir(recipe_dir)) if os.path.isdir(recipe_dir) else []
    res["cancel_download"] = {"job": dl.job_label.text(), "error": dl.error_label.text(),
                              "interrupts": dl_engine.interrupts,
                              "new_layers": [n for n in top_level(doc) if n not in before],
                              "new_recipes": [n for n in recipes_after if n not in recipes_before],
                              "buttons": buttons_enabled(dl),
                              "cancel_enabled": dl.cancel_button.isEnabled()}

    # A second job requested while one runs is ignored; Cancel still reaches the first one.
    import sys
    from PyQt5.QtWidgets import QWidget
    re_engine = PanelEngine()
    re_engine.block = True
    re_panel = make_panel(doc, re_engine)
    re_panel.prompt_edit.setPlainText("a red apple")
    reentry = {}

    def second_job():
        runs = len(re_engine.graphs)
        re_panel.on_upscale(2)
        reentry["extra_runs"] = len(re_engine.graphs) - runs
        reentry["cancel_enabled"] = re_panel.cancel_button.isEnabled()
        re_panel.cancel_button.click()

    QTimer.singleShot(200, second_job)
    re_panel.generate_button.click()
    reentry["interrupts"] = re_engine.interrupts
    reentry["buttons"] = buttons_enabled(re_panel)
    res["reentry"] = reentry

    # Destroying the panel during a job must not raise into Krita's excepthook.
    hooked = []
    old_hook = sys.excepthook
    sys.excepthook = lambda *exc: hooked.append(f"{exc[0].__name__}: {exc[1]}")
    try:
        host = QWidget()
        gone_engine = PanelEngine()
        gone_engine.block = True
        gone = make_panel(doc, gone_engine)
        gone.setParent(host)
        gone.prompt_edit.setPlainText("a red apple")

        def destroy():
            host.deleteLater()
            gone_engine._released.set()

        QTimer.singleShot(200, destroy)
        try:
            gone.generate_button.click()
        except RuntimeError as exc:  # a raise here would also reach Krita's excepthook
            hooked.append(f"RuntimeError: {exc}")
        process_events_until(lambda: False, timeout_ms=300)
    finally:
        sys.excepthook = old_hook
    res["destroyed_mid_job"] = hooked

    # Spanish panel: Spanish labels and the visible non-English notice.
    es = make_panel(doc, PanelEngine(reachable=False), language="es")
    res["server_down_es"] = (process_events_until(lambda: "no disponible" in es.server_label.text()),
                             es.server_label.text())
    es.prompt_edit.setPlainText("un gato jugando con un perro")
    es.enhance_button.click()
    res["spanish"] = {"generate_text": es.generate_button.text(), "notice_hidden": es.notice_label.isHidden(),
                      "notice": es.notice_label.text(), "positive": es.positive_edit.toPlainText(),
                      "expected_notice": i18n.tr("notice_not_english", "es")}
    es.prompt_edit.setPlainText("   ")
    es.enhance_button.click()
    res["spanish_empty"] = es.error_label.text()

    # No active document.
    lonely = make_panel(None, PanelEngine())
    lonely.prompt_edit.setPlainText("a red apple")
    lonely.generate_button.click()
    res["no_document"] = lonely.error_label.text()

    # Unsaved document: the warning reaches the result area.
    unsaved = new_document("unsaved-ui", 64, 48)
    un = make_panel(unsaved, PanelEngine())
    un.prompt_edit.setPlainText("a red apple")
    un.generate_button.click()
    res["unsaved"] = {"result": un.result_label.text(), "top_level": top_level(unsaved)}
    unsaved.close()

    # Edited enhanced prompts reach the job; a prompt changed after Enhance is enhanced again.
    def clip_texts(record):
        return sorted(record["prompts"])

    ed_engine = PanelEngine()
    ed = make_panel(doc, ed_engine)
    ed.prompt_edit.setPlainText("a lighthouse at dusk")
    ed.enhance_button.click()
    ed.positive_edit.setPlainText("EDITED POSITIVE lighthouse")
    ed.negative_edit.setPlainText("EDITED NEGATIVE")
    ed.generate_button.click()
    process_events_until(lambda: all(buttons_enabled(ed).values()))
    res["edited_prompts"] = clip_texts(ed_engine.graphs[-1])
    ed.prompt_edit.setPlainText("a castle at dawn")
    ed.generate_button.click()
    process_events_until(lambda: all(buttons_enabled(ed).values()))
    res["stale_prompts"] = {"texts": clip_texts(ed_engine.graphs[-1]),
                            "positive_field": ed.positive_edit.toPlainText()}

    # "Mark with brush" with a window and a view: the status confirms the brush color and size, and
    # whatever brush the user had (an eraser preset, the eraser mode) becomes a plain solid brush.
    view_calls = {}

    class FakeAction:
        def __init__(self, name, checked=False):
            self.name, self.checked = name, checked

        def trigger(self):
            view_calls.setdefault("triggered", []).append(self.name)
            if self.name == "erase_action":
                self.checked = not self.checked

        def isChecked(self):
            return self.checked

    erase = FakeAction("erase_action", checked=True)  # the user left Krita in eraser mode

    class FakeView:
        def canvas(self):
            return None

        def setForeGroundColor(self, color):
            pass

        def setBrushSize(self, size):
            pass

        def setCurrentBrushPreset(self, preset):
            view_calls["preset"] = preset

        def setCurrentBlendingMode(self, mode):
            view_calls["blend"] = mode

        def setPaintingOpacity(self, opacity):
            view_calls["opacity"] = opacity

    class FakeWindow:
        def activeView(self):
            return FakeView()

    class FakeBrushKrita:
        def activeDocument(self):
            return doc

        def activeWindow(self):
            return FakeWindow()

        def action(self, name):
            return erase if name == "erase_action" else FakeAction(name)

        def resources(self, kind):
            return {"a) Eraser Soft": "ERASER", "b) Basic-1": "BASIC-1"} if kind == "preset" else {}

    brush_panel = make_panel(doc, PanelEngine(), krita=lambda: FakeBrushKrita())
    brush_panel.mark_button.click()
    res["brush_status"] = {"text": brush_panel.result_label.text(),
                           "top": top_level(doc)[-1]}
    res["brush_reset"] = {"preset": view_calls.get("preset"), "blend": view_calls.get("blend"),
                          "opacity": view_calls.get("opacity"), "eraser_on": erase.isChecked()}

    # Settings: saved to a file, shown in the estimate and passed to the operation.
    settings_path = os.path.join(out_dir, "settings.json")
    set_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                 for k, v in vars(real_ops).items()})
    settings_doc = new_document("settings-ui", 120, 80)
    sp = make_panel(settings_doc, PanelEngine(), ops=set_ops, config_path=settings_path)
    res["settings_tab"] = "settings" in sp.tab_pages
    res["settings_defaults"] = {"steps": sp.settings_steps.value(), "sampler": sp.settings_sampler.currentText()}
    sp.settings_steps.setValue(8)
    sp.settings_cfg.setValue(6.5)
    sp.settings_save_button.click()
    with open(settings_path) as saved_file:
        saved = json.load(saved_file)
    res["settings_saved"] = {"text": sp.settings_status.text(), "file": saved,
                             "estimate": sp.estimate_label.text()}
    settings_selection = Selection()
    settings_selection.select(10, 10, 20, 20, 255)
    settings_doc.setSelection(settings_selection)
    sp.remove_button.click()
    res["settings_job_steps"] = getattr(set_ops.remove.calls[-1].get("settings"), "steps", None)
    res["settings_recipes_default"] = sp.settings_save_recipes.isChecked()
    sp.settings_save_recipes.setChecked(False)
    sp.settings_save_button.click()
    with open(settings_path) as saved_file:
        res["settings_recipes_file"] = json.load(saved_file).get("save_recipes")
    settings_doc.setSelection(settings_selection)  # the first Remove used it up
    sp.remove_button.click()
    res["settings_recipes_job"] = getattr(set_ops.remove.calls[-1].get("settings"), "save_recipes",
                                          None)
    sp.settings_url.setText("ftp://example.com")
    sp.settings_save_button.click()
    res["settings_bad_url"] = sp.settings_status.text()
    res["settings_url_kept"] = sp.settings_url.text()
    settings_doc.close()

    # The model follows the request: photo, painting or anime, among the server's checkpoints.
    class ModelEngine(PanelEngine):
        def checkpoints(self):
            return ["NoobAI-XL-Vpred-v1.0.safetensors", "RealVisXL_V5.0_fp16.safetensors",
                    "dreamshaper_8.safetensors", "novaAnimeXL_ilV125.safetensors",
                    "zavychromaxl_v80.safetensors", "DreamShaperXL_Turbo_v2_1.safetensors",
                    "PaintersCheckpoint_1.1.safetensors"]

        def controlnets(self):
            return ["control_v11p_sd15_canny_fp16.safetensors",
                    "xinsir-controlnet-union-sdxl-1.0-promax.safetensors"]

    model_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                   for k, v in vars(real_ops).items()})
    model_doc = new_document("models-ui", 120, 80)
    mp = make_panel(model_doc, ModelEngine(), ops=model_ops,
                    config_path=os.path.join(out_dir, "models-settings.json"))
    res["models_listed"] = process_events_until(lambda: "zavychromaxl" in mp.models_label.text())
    res["models_label"] = mp.models_label.text()
    used = lambda op: getattr(getattr(model_ops, op).calls[-1].get("settings"), "checkpoint", None)
    mp.prompt_edit.setPlainText("a cat on a sofa")
    mp.generate_button.click()
    res["model_photo"] = used("generate")
    res["model_result"] = mp.result_label.text()
    mp.painting_radio.setChecked(True)  # Drawing or painting: the artistic model, no painter needed
    mp.generate_button.click()
    res["model_painting"] = used("generate")
    mp.photo_radio.setChecked(True)
    mp.prompt_edit.setPlainText("an anime girl with a sword")
    mp.generate_button.click()
    res["model_anime"] = used("generate")
    mp.catalog_picker.choose("vincent_van_gogh")
    mp.technique_description_edit.setText("a cat on a sofa")
    mp.mix_button.click()
    res["model_mix"] = used("mix")
    mix_settings = model_ops.mix.calls[-1]["settings"]
    res["model_mix_sampler"] = [mix_settings.steps, mix_settings.cfg, mix_settings.sampler_name]
    photo_settings = model_ops.generate.calls[0]["settings"]
    res["model_photo_sampler"] = [photo_settings.steps, photo_settings.cfg]
    mp.technique_description_edit.setText("")
    mp.mix_button.click()  # with the edges kept, an empty description is enough
    res["mix_empty_kept"] = {"prompt": model_ops.mix.calls[-1]["args"][0],
                             "error": mp.error_label.text()}
    mp.technique_description_edit.setText("a cat on a sofa")
    res["mix_fidelity"] = {"default": mp.technique_fidelity.value(),
                           "sent": model_ops.mix.calls[-1].get("fidelity")}
    mp.technique_fidelity.setValue(0)
    mp.mix_button.click()
    res["mix_fidelity"]["off"] = model_ops.mix.calls[-1].get("fidelity")
    res["mix_style_reference"] = {"default": mp.technique_style_reference.value(),
                                  "sent_default": model_ops.mix.calls[-1].get("style_reference")}
    mp.technique_style_reference.setValue(0.7)
    mp.mix_button.click()
    res["mix_style_reference"]["sent"] = model_ops.mix.calls[-1].get("style_reference")
    res["mix_people"] = {"default": mp.technique_people.value(),
                         "sent_default": model_ops.mix.calls[-1].get("people_strength"),
                         "special": mp.technique_people.specialValueText()}
    res["mix_people_model"] = {"checked": mp.technique_people_model.isChecked(),
                               "enabled": mp.technique_people_model.isEnabled(),
                               "sent": model_ops.mix.calls[-1].get("people_checkpoint")}
    mp.technique_people_model.setChecked(False)
    mp.mix_button.click()
    res["mix_people_model"]["off"] = model_ops.mix.calls[-1].get("people_checkpoint")
    mp.technique_people_model.setChecked(True)
    mp._checkpoints = [n for n in mp._checkpoints if not n.startswith("Painters")]
    mp._update_people_model()
    mp.mix_button.click()
    res["mix_people_model"]["missing"] = {"sent": model_ops.mix.calls[-1].get("people_checkpoint"),
                                          "enabled": mp.technique_people_model.isEnabled()}
    mp._checkpoints.append("PaintersCheckpoint_1.1.safetensors")
    mp._update_people_model()
    res["mix_faces"] = {"default": mp.technique_faces.value(),
                        "sent_default": model_ops.mix.calls[-1].get("face_identity"),
                        "special": mp.technique_faces.specialValueText()}
    mp.technique_people.setValue(0.4)
    mp.technique_faces.setValue(0)
    mp.mix_button.click()
    res["mix_people"]["on"] = model_ops.mix.calls[-1].get("people_strength")
    res["mix_faces"]["off"] = model_ops.mix.calls[-1].get("face_identity")
    mp.technique_people.setValue(0)
    mp.technique_faces.setValue(0.6)
    mp.technique_style_reference.setValue(0)
    mp.technique_fidelity.setValue(0.8)
    model_selection = Selection()
    model_selection.select(10, 10, 20, 20, 255)
    model_doc.setSelection(model_selection)
    mp.remove_button.click()  # after a painting technique the canvas is a painting
    res["model_after_mix"] = used("remove")
    # with ZavyChroma gone the turbo model paints, with its own sampler settings
    mp._checkpoints = [n for n in mp._checkpoints if not n.startswith("zavychroma")]
    mp.mix_button.click()
    turbo = model_ops.mix.calls[-1]["settings"]
    res["model_turbo"] = [turbo.checkpoint, turbo.steps, turbo.cfg, turbo.sampler_name]
    mp.settings_auto_model.setChecked(False)
    mp.settings_save_button.click()
    mp.mix_button.click()
    res["model_off"] = used("mix")
    model_doc.close()

    # Detect: people, objects and their parts, marked for an operation or selected.
    from krita_atelier.vision.detect import Detection
    from krita_atelier.vision.inventory import Item
    from segment import mask_image
    det_doc = new_document("detect-ui", 120, 80)
    seen_listings = []

    def fake_detect(doc, listing, engine=None, settings=None, on_progress=None):
        seen_listings.append(listing)
        if listing and listing[0][0] == "woman":
            items = [Item("woman-1", "woman", (10, 10, 40, 40)), Item("face-1", "face", (20, 20, 10, 10), "woman-1"),
                     Item("hand-1", "hand", (12, 40, 8, 8), "woman-1")]
            return Detection(items, {"woman-1": mask_image(120, 80, [(10, 10, 40, 40)]),
                                     "face-1": mask_image(120, 80, [(20, 20, 10, 10)]),
                                     "hand-1": mask_image(120, 80, [(12, 40, 8, 8)])})
        items = [Item("clock-1", "clock", (10, 10, 40, 40)), Item("dial-1", "dial", (20, 20, 10, 10), "clock-1")]
        return Detection(items, {"clock-1": mask_image(120, 80, [(10, 10, 40, 40)]),
                                 "dial-1": mask_image(120, 80, [(20, 20, 10, 10)])})
    det_ops = SimpleNamespace(**vars(real_ops))
    det_ops.detect = fake_detect
    dt = make_panel(det_doc, PanelEngine(), ops=det_ops)
    dt.show_tab("detect")  # the user works in the Detect tab
    dt.detect_request_edit.setText("clock: dial")
    dt.detect_button.click()
    process_events_until(lambda: dt.detect_tree.topLevelItemCount() > 0)
    top = dt.detect_tree.topLevelItem(0)
    res["detect_tree"] = {"listing": seen_listings[-1], "top": top.text(0) if top else None,
                          "children": [top.child(i).text(0) for i in range(top.childCount())] if top else []}
    # Finish: Find subjects lists everything (Detect's own job) and the picked items, one or
    # several, are the subject of Focus and Depth of field
    fin_doc = new_document("finish-subjects", 120, 80)
    fs = make_panel(fin_doc, PanelEngine(), ops=det_ops)
    fs.show_tab("finish")
    fs.subject_edit.setText("woman: face, hand")
    fs.find_subjects_button.click()
    process_events_until(lambda: fs.finish_tree.topLevelItemCount() > 0)
    woman = fs.finish_tree.topLevelItem(0)
    finish = {"listing": seen_listings[-1], "top": woman.text(0) if woman else None,
              "children": [woman.child(i).text(0) for i in range(woman.childCount())] if woman else [],
              "subject_before": fs._subject_mask is not None}
    woman.child(0).setSelected(True)  # face
    woman.child(1).setSelected(True)  # hand
    mask = fs._subject_mask
    at = lambda x, y: mask.pixelColor(x, y).red() if mask is not None else None  # noqa: E731
    fin_preview = next((n for n in fin_doc.rootNode().childNodes() if n.name() == "Atelier preview"), None)
    finish["union"] = {"face": at(25, 25), "hand": at(15, 44), "woman_only": at(45, 45),
                       "size": [mask.width(), mask.height()] if mask is not None else None}
    finish["label"] = fs.subject_label.text()
    finish["preview"] = fin_preview is not None
    fs.finish_checks["focus"].setChecked(True)
    fs.finish_button.click()
    process_events_until(lambda: fs._job is None)
    finish["focus"] = {"error": fs.error_label.text(),
                       "layers": [n.name() for n in fin_doc.rootNode().childNodes()]}
    fs.finish_tree.clearSelection()
    finish["cleared"] = {"subject": fs._subject_mask is None, "label": fs.subject_label.text()}
    woman.child(0).setSelected(True)
    fs._subject_found([SimpleNamespace(mask=mask_image(120, 80, [(60, 10, 30, 30)]),
                                       bbox=(60, 10, 30, 30), name="cat")])  # by name instead
    finish["by_name"] = {"picked": len(fs.finish_tree.selectedItems()),
                         "label": fs.subject_label.text(),
                         "at_cat": fs._subject_mask.pixelColor(70, 20).red()}
    res["finish_subjects"] = finish
    fin_doc.close()
    dt.detect_mark_buttons["replace"].click()
    res["detect_none_checked"] = dt.error_label.text()
    preview_of = lambda: next((n for n in det_doc.rootNode().childNodes() if n.name() == "Atelier preview"), None)
    top.child(0).setSelected(True)  # a click on "dial" in the list
    shown = preview_of()
    res["detect_preview"] = {"shown": shown is not None,
                             "dial": list(bytes(shown.pixelData(25, 25, 1, 1))) if shown else None,
                             "clock_only": bytes(shown.pixelData(12, 12, 1, 1))[3] if shown else None}
    dt.show_tab("remove")
    res["detect_preview_other_tab"] = preview_of() is None
    dt.show_tab("detect")
    res["detect_preview_back"] = preview_of() is not None
    dt.detect_select_button.click()
    sel = det_doc.selection()
    res["detect_selection"] = [sel.x(), sel.y(), sel.width(), sel.height()] if sel else None
    dt.show_tab("remove")  # the selection made in Detect is what Remove will use
    res["area_after_select"] = dt.area_labels["remove"].text()
    dt.show_tab("modify")  # the selection becomes Modify's mark, to retouch with brush or eraser
    dt.selection_mark_buttons["modify"].click()
    mod_mark = next((n for n in det_doc.rootNode().childNodes() if n.name() == "Atelier mark: modify"), None)
    left = det_doc.selection()
    res["selection_to_mark"] = {
        "painted": bytes(mod_mark.pixelData(25, 25, 1, 1))[3] if mod_mark else None,
        "outside": bytes(mod_mark.pixelData(12, 12, 1, 1))[3] if mod_mark else None,
        # None, not an empty 0x0 selection: Krita keeps an empty one live and the brush and
        # the eraser then paint nowhere
        "deselected": left is None,
        "active": det_doc.activeNode().name() if det_doc.activeNode() else None,
        "area": dt.area_labels["modify"].text(), "error": dt.error_label.text(),
        "result": dt.result_label.text()}
    dt.clear_mark_buttons["modify"].click()
    dt.selection_mark_buttons["modify"].click()  # nothing selected any more
    res["selection_to_mark_empty"] = dt.error_label.text()
    dt.show_tab("detect")
    dt.detect_select_button.click()  # selected again for the next steps
    dt.detect_mark_buttons["replace"].click()
    mark_node = next((n for n in det_doc.rootNode().childNodes() if n.name() == "Atelier mark: replace"), None)
    painted = bytes(mark_node.pixelData(25, 25, 1, 1))[3] if mark_node else None
    outside = bytes(mark_node.pixelData(12, 12, 1, 1))[3] if mark_node else None
    res["detect_marked"] = {"painted": painted, "outside": outside, "error": dt.error_label.text(),
                            "tab": dt._current_tab() == "replace",
                            "result": dt.result_label.text(), "preview_gone": preview_of() is None,
                            "list_cleared": not dt.detect_tree.selectedItems()}
    res["area_mark_and_selection"] = dt.area_labels["replace"].text()
    dt.show_tab("detect")
    top.setSelected(True)
    dt.detect_clear_button.click()
    res["detect_cleared"] = [not dt.detect_tree.selectedItems(), preview_of() is None]
    # what Detect picked names what Remove takes out with Klein (no guess by the vision model)
    dt.remove_what_edit.setText("something else")
    top.setSelected(True)
    top.child(0).setSelected(True)
    dt.detect_mark_buttons["remove"].click()
    res["detect_names_remove"] = {"mark": dt.remove_what_edit.text(), "error": dt.error_label.text()}
    dt.clear_mark_buttons["remove"].click()
    dt.show_tab("detect")
    top.setSelected(True)
    dt.detect_select_button.click()
    res["detect_names_remove"]["select"] = dt.remove_what_edit.text()
    dt.remove_what_edit.clear()
    dt.show_tab("detect")
    top.child(0).setSelected(True)
    dt.detect_mark_buttons["replace"].click()  # another tab's mark leaves Remove's field alone
    res["detect_names_remove"]["replace"] = dt.remove_what_edit.text()
    dt.clear_mark_buttons["replace"].click()
    det_doc.setSelection(None)
    requests = []

    def lister(png, client, request="", language="en"):
        from krita_atelier.vision.inventory import Listing
        requests.append((bytes(png[:4]) == b"\x89PNG", request, language))
        return Listing([("woman", ["face", "hand"])], {"woman": "mujer"})
    dl = make_panel(det_doc, PanelEngine(), ops=det_ops, llm_client=lambda: FakeLlm(status="ready"),
                    object_lister=lister, language="es")
    process_events_until(lambda: dl.llm_toggle.isChecked())
    dl.detect_request_edit.setText("las manos")
    dl.detect_button.click()
    res["detect_with_model_ready"] = process_events_until(lambda: len(seen_listings) == 2)
    process_events_until(lambda: dl.detect_tree.topLevelItemCount() > 0)
    es_top = dl.detect_tree.topLevelItem(0)
    res["detect_with_model"] = {"requests": requests, "listing": seen_listings[-1],
                                "labels": [es_top.text(0)] + [es_top.child(i).text(0) for i in range(es_top.childCount())]
                                if es_top else []}
    off = make_panel(det_doc, PanelEngine(), ops=det_ops)
    off.detect_button.click()
    process_events_until(lambda: len(seen_listings) == 3)
    res["detect_default"] = [name for name, _ in seen_listings[-1]]
    det_doc.close()

    # Enhance details: faces, hands and feet, at the chosen strength.
    from krita_atelier.operations.details import DetailsResult
    from krita_atelier.recipes.recipe import Recipe
    detail_calls = []

    def fake_details(doc, kinds, strength=0.4, seed=None, engine=None, settings=None, on_progress=None):
        detail_calls.append({"kinds": kinds, "strength": strength, "checkpoint": settings.checkpoint})
        recipe = Recipe(operation="enhance_details", user_prompt="", positive="", negative="",
                        checkpoint=settings.checkpoint, seed=1, params={})
        return DetailsResult([], recipe, None, [], {kind: (2 if kind == "hand" else 1) for kind in kinds})
    dt_ops = SimpleNamespace(**vars(real_ops))
    dt_ops.enhance_details = fake_details
    dd_doc = new_document("details-ui", 60, 40)
    dd = make_panel(dd_doc, PanelEngine(), ops=dt_ops)
    res["details_defaults"] = {"checks": {k: c.isChecked() for k, c in dd.details_checks.items()},
                               "strength": dd.details_strength.value()}
    dd.details_checks["foot"].setChecked(False)
    dd.details_strength.setValue(0.55)
    dd.details_button.click()
    res["details_run"] = {"call": detail_calls[-1] if detail_calls else None,
                          "result": dd.result_label.text(), "error": dd.error_label.text()}
    for check in dd.details_checks.values():
        check.setChecked(False)
    dd.details_button.click()
    res["details_none_checked"] = {"error": dd.error_label.text(), "calls": len(detail_calls)}
    # Marked mode: only what the user painted, as the chosen kind.
    marked_calls = []

    def fake_marked(doc, selection, kind, strength=0.4, seed=None, engine=None, settings=None,
                    on_progress=None):
        marked_calls.append({"kind": kind, "strength": strength,
                             "box": [selection.x(), selection.y(), selection.width(), selection.height()]})
        recipe = Recipe(operation="enhance_details", user_prompt="", positive="", negative="",
                        checkpoint=settings.checkpoint, seed=1, params={})
        return DetailsResult([], recipe, None, [], {kind: 1})
    dt_ops.enhance_marked = fake_marked
    res["details_auto_state"] = {"auto": dd.details_auto_radio.isChecked(),
                                 "kind_shown": not dd.details_kind_combo.isHidden(),
                                 "mark_shown": not dd.details_mark_row.isHidden()}
    dd.details_marked_radio.setChecked(True)
    res["details_marked_state"] = {"kind_shown": not dd.details_kind_combo.isHidden(),
                                   "checks_enabled": any(c.isEnabled() for c in dd.details_checks.values()),
                                   "mark_shown": not dd.details_mark_row.isHidden()}
    dd.details_button.click()
    res["details_marked_no_mark"] = {"error": dd.error_label.text(), "calls": len(marked_calls)}
    from krita_atelier.operations import mark as mark_ops
    mark_ops.mark_from_masks(dd_doc, "details", [mask_image(60, 40, [(10, 10, 20, 20)])])
    dd.details_kind_combo.setCurrentIndex(dd.details_kind_combo.findData("face"))
    dd.details_button.click()
    res["details_marked_run"] = {"call": marked_calls[-1] if marked_calls else None,
                                 "result": dd.result_label.text(), "error": dd.error_label.text()}
    dd_doc.close()

    # Save everything: the generated layers and the final image, named automatically.
    from krita_atelier.workbench import nodes as wb_nodes
    save_doc = new_document("save-ui", 40, 30)
    flat = QImage(40, 30, QImage.Format_ARGB32)
    flat.fill(QColor(0, 180, 0))
    wb_nodes.add_paint_layer(save_doc, save_doc.rootNode(), "Generated", flat)
    wb_nodes.add_paint_layer(save_doc, save_doc.rootNode(), "Technique: Andy Warhol", flat)
    sv = make_panel(save_doc, PanelEngine())
    sv._pictures_dir = lambda: "/pictures"
    res["save_default_folder"] = sv.default_save_folder(save_doc)
    save_folder = os.path.join(out_dir, "saved-ui")
    sv.save_folder_edit.setText(save_folder)
    sv.save_all_button.click()
    res["save_all"] = {"files": sorted(os.listdir(save_folder)), "result": sv.result_label.text(),
                       "error": sv.error_label.text(), "folder": save_folder}
    sv.save_final_check.setChecked(False)
    before_files = set(os.listdir(save_folder))
    sv.save_all_button.click()
    res["save_without_final"] = sorted(set(os.listdir(save_folder)) - before_files)
    save_doc.close()

    # Save without a folder: a dated folder per save under Pictures/Krita Atelier; a document with
    # recipes asks images only or images and recipes (Cancel saves nothing).
    pictures = os.path.join(out_dir, "pictures")
    rec_doc = new_document("rec-ui", 40, 30)
    wb_nodes.add_paint_layer(rec_doc, rec_doc.rootNode(), "Generated", flat)
    rec_kra = os.path.join(out_dir, "rec-ui.kra")
    rec_doc.saveAs(rec_kra)
    rec_doc.waitForDone()
    os.makedirs(os.path.join(out_dir, "rec-ui.atelier"), exist_ok=True)
    with open(os.path.join(out_dir, "rec-ui.atelier", "20261121-101010-generate.json"), "w") as f:
        f.write("{}")
    rv = make_panel(rec_doc, PanelEngine())
    rv._pictures_dir = lambda: pictures
    answers = []
    rv._save_asker = lambda: answers.pop(0)
    saves = {}
    for answer in ("recipes", "images", None):
        answers.append(answer)
        before = set(os.listdir(os.path.join(pictures, "Krita Atelier"))) if os.path.isdir(
            os.path.join(pictures, "Krita Atelier")) else set()
        rv.save_all_button.click()
        after = set(os.listdir(os.path.join(pictures, "Krita Atelier"))) if os.path.isdir(
            os.path.join(pictures, "Krita Atelier")) else set()
        new = sorted(after - before)
        saves[str(answer)] = {
            "folders": [name.split(" · ")[1] if " · " in name else name for name in new],
            "dated": all(len(name) > 16 and name[4] == "-" and name[13] == "-" for name in new),
            "files": sorted(os.listdir(os.path.join(pictures, "Krita Atelier", new[0])))
            if new else [],
            "recipes": sorted(os.listdir(os.path.join(pictures, "Krita Atelier", new[0], "recipes")))
            if new and os.path.isdir(os.path.join(pictures, "Krita Atelier", new[0], "recipes"))
            else []}
    res["save_dated"] = saves
    rec_doc.close()

    # Change face: a reference image for every face, or only the selected ones.
    class SwapEngine(PanelEngine):
        def checkpoints(self):
            return ["RealVisXL_V5.0_fp16.safetensors"]

        def face_swappers(self):
            return ["inswapper_128.onnx"]

    face_doc = new_document("face-ui", 160, 120)
    face_ops = SimpleNamespace(**vars(real_ops))
    face_ops.swap_faces = Recorder(real_ops.swap_faces)
    fs = make_panel(face_doc, SwapEngine(), ops=face_ops)
    process_events_until(lambda: bool(fs._face_swappers))
    reference = os.path.join(out_dir, "face-reference.png")
    ref_img = QImage(40, 50, QImage.Format_ARGB32)
    ref_img.fill(QColor(220, 180, 160))
    ref_img.save(reference)
    fs.faceswap_button.click()  # no reference yet
    res["faceswap_no_reference"] = {"error": fs.error_label.text(),
                                    "calls": len(face_ops.swap_faces.calls)}
    fs.faceswap_reference_edit.setText(reference)
    fs.faceswap_button.click()
    call = face_ops.swap_faces.calls[-1]
    res["faceswap_all"] = {"args": call["args"], "selection": call.get("selection"),
                           "restore": call.get("restore"), "detail": call.get("detail"),
                           "look": [call.get("tone"), call.get("texture")],
                           "error": fs.error_label.text(),
                           "layers": top_level(face_doc)}
    fs.faceswap_selected_radio.setChecked(True)
    fs.faceswap_restore_check.setChecked(False)
    fs.faceswap_detail_check.setChecked(False)
    fs.faceswap_tone_check.setChecked(False)
    fs.faceswap_texture_check.setChecked(False)
    face_doc.setSelection(Selection())
    calls = len(face_ops.swap_faces.calls)
    fs.faceswap_button.click()  # only the selection, but nothing selected
    res["faceswap_no_selection"] = {"error": fs.error_label.text(),
                                    "calls": len(face_ops.swap_faces.calls) - calls}
    face_selection = Selection()
    face_selection.select(10, 10, 40, 40, 255)
    face_doc.setSelection(face_selection)
    fs.faceswap_button.click()
    call = face_ops.swap_faces.calls[-1]
    res["faceswap_selected"] = {"selection": call.get("selection") is not None,
                                "restore": call.get("restore"), "detail": call.get("detail"),
                                "look": [call.get("tone"), call.get("texture")],
                                "error": fs.error_label.text()}
    # Both swap models installed: the user picks one; HyperSwap first, without restoration
    class TwoSwappers(SwapEngine):
        def face_swappers(self):
            return ["inswapper_128.onnx", "hyperswap_1a_256.onnx"]

    two = make_panel(face_doc, TwoSwappers(), ops=face_ops)
    process_events_until(lambda: two.faceswap_model_combo.count() > 0)
    combo = two.faceswap_model_combo
    res["faceswap_models"] = {"items": [combo.itemText(i) for i in range(combo.count())],
                              "data": [combo.itemData(i) for i in range(combo.count())],
                              "current": combo.currentData(),
                              "restore": two.faceswap_restore_check.isChecked()}
    combo.setCurrentIndex(combo.findData("inswapper_128.onnx"))
    res["faceswap_models"]["restore_inswapper"] = two.faceswap_restore_check.isChecked()
    two.faceswap_reference_edit.setText(reference)
    two.faceswap_all_radio.setChecked(True)
    two.faceswap_button.click()
    res["faceswap_models"]["called"] = face_ops.swap_faces.calls[-1].get("swapper")
    res["faceswap_models"]["single"] = [fs.faceswap_model_combo.count(),
                                        fs.faceswap_model_combo.currentData()]
    # Several faces: find them, pick some in the list (coloured on the canvas), change only those.
    from krita_atelier.operations import preview as _preview
    fs.show_tab("faceswap")
    fs.faceswap_find_button.click()
    res["faces_found"] = {"items": [fs.faceswap_faces_list.item(i).text()
                                    for i in range(fs.faceswap_faces_list.count())],
                          "result": fs.result_label.text()}
    fs.faceswap_faces_list.item(0).setSelected(True)
    res["faces_picked"] = {"radio": fs.faceswap_chosen_radio.isChecked(),
                           "preview": _preview.find(face_doc) is not None}
    fs.faceswap_button.click()
    call = face_ops.swap_faces.calls[-1]
    res["faces_swapped"] = {"selection": call.get("selection") is not None,
                            "error": fs.error_label.text()}
    fs.faceswap_faces_list.clearSelection()
    fs.faceswap_chosen_radio.setChecked(True)
    calls = len(face_ops.swap_faces.calls)
    fs.faceswap_button.click()
    res["faces_none_picked"] = {"error": fs.error_label.text(),
                                "calls": len(face_ops.swap_faces.calls) - calls}
    fs.faceswap_all_radio.setChecked(True)
    raw = lambda d: [n.name() for n in d.rootNode().childNodes() if n.type() != "selectionmask"]
    res["sources_tagged"] = raw(face_doc)
    # a second image, visible too: the new layer carries both, and the panel says so
    second = QImage(160, 120, QImage.Format_ARGB32)
    second.fill(QColor(0, 0, 200))
    from krita_atelier.workbench import nodes as _nodes
    _nodes.add_paint_layer(face_doc, face_doc.rootNode(), "foto dos", second,
                           above=face_doc.rootNode().childNodes()[-1])
    face_doc.setSelection(Selection())
    fs.faceswap_all_radio.setChecked(True)
    fs.faceswap_button.click()
    res["sources_mixed"] = {"top": raw(face_doc)[-1], "result": fs.result_label.text()}
    fs.show_tab("save")
    res["sources_list"] = [fs.save_image_combo.itemText(i) for i in range(fs.save_image_combo.count())]
    fs.save_image_combo.setCurrentIndex(fs.save_image_combo.findData("Background"))
    fs.consolidate_button.click()
    res["sources_final"] = {"top": raw(face_doc)[-1], "result": fs.result_label.text(),
                            "error": fs.error_label.text()}
    missing = make_panel(face_doc, PanelEngine(), ops=face_ops)  # ReActor not installed
    missing.faceswap_reference_edit.setText(reference)
    process_events_until(lambda: False, 300)
    calls = len(face_ops.swap_faces.calls)
    missing.faceswap_button.click()
    res["faceswap_missing"] = {"error": missing.error_label.text(),
                               "calls": len(face_ops.swap_faces.calls) - calls}
    face_doc.close()

    # Reference roles: a style photo limited to the selection and the shared mood reach generate.
    roles_doc = new_document("roles-ui", 200, 160)
    roles_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection"
                                   else v for k, v in vars(real_ops).items()})
    rp = make_panel(roles_doc, PanelEngine(), ops=roles_ops)
    rp._mood_describer = lambda paths, client=None: "golden hour light, warm earthy tones"
    look = os.path.join(out_dir, "look.png")
    look_img = QImage(16, 16, QImage.Format_ARGB32)
    look_img.fill(QColor(9, 8, 7))
    look_img.save(look)
    rp.add_reference(look)
    options = rp.reference_options[rp.reference_widgets[0][3]]
    rp.reference_widgets[0][1].setValue(0.8)
    options["role"].setCurrentIndex(options["role"].findData("style"))
    options["region"].setChecked(True)  # no selection yet: refused
    res["roles_no_selection"] = {"error": rp.error_label.text(),
                                 "checked": options["region"].isChecked()}
    sel = Selection()
    sel.select(10, 10, 30, 20, 255)
    roles_doc.setSelection(sel)
    options["region"].setChecked(True)
    rp.describe_mood_button.click()
    res["mood_described"] = (process_events_until(lambda: rp.mood_edit.text() != ""),
                             rp.mood_edit.text())
    roles_doc.setSelection(Selection())  # the region was kept when ticked
    rp.prompt_edit.setPlainText("a quiet harbour at dawn")
    rp.generate_button.click()
    process_events_until(lambda: bool(roles_ops.generate.calls))
    call = roles_ops.generate.calls[-1] if roles_ops.generate.calls else {}
    spec = call.get("references", [None])[0]
    res["roles_generate"] = {
        "role": getattr(spec, "role", None), "weight": getattr(spec, "weight", None),
        "region_size": [spec.region.width(), spec.region.height()] if getattr(spec, "region", None)
        else None,
        "inside": spec.region.pixelColor(20, 15).red() if getattr(spec, "region", None) else None,
        "outside": spec.region.pixelColor(150, 120).red() if getattr(spec, "region", None) else None,
        "mood": call.get("mood"), "error": rp.error_label.text()}
    options["role"].setCurrentIndex(options["role"].findData("structure"))
    res["structure_region"] = [options["region"].isChecked(), options["region"].isEnabled()]
    options["role"].setCurrentIndex(options["role"].findData("general"))
    rp.mood_edit.clear()
    res["general_again"] = [list(r) if isinstance(r, tuple) else r for r in
                            __import__("krita_atelier.ui.payload", fromlist=["x"]).reference_payload(
                                rp.reference_entries())]

    # Dropping image files: the References tab adds a row per image, the face field takes one;
    # a dropped text file is refused.
    from PyQt5.QtCore import QMimeData, QPoint, QUrl
    from PyQt5.QtGui import QDropEvent, QDragEnterEvent
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtCore import Qt as QtNs
    notes = os.path.join(out_dir, "notes.txt")
    with open(notes, "w") as handle:
        handle.write("not an image")

    def drop(widget, paths):
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
        enter = QDragEnterEvent(QPoint(5, 5), QtNs.CopyAction, mime, QtNs.LeftButton, QtNs.NoModifier)
        QApplication.sendEvent(widget, enter)
        accepted = enter.isAccepted()
        if accepted:
            QApplication.sendEvent(widget, QDropEvent(QPoint(5, 5), QtNs.CopyAction, mime,
                                                      QtNs.LeftButton, QtNs.NoModifier))
        return accepted

    before_rows = len(rp.reference_widgets)
    res["drop_references"] = {
        "accepted": drop(rp.tab_pages["references"].widget(), [look, notes, ref_red_path(out_dir)]),
        "added": [os.path.basename(p) for p, _ in rp.reference_rows()[before_rows:]],
        "text_refused": drop(rp.tab_pages["references"].widget(), [notes]),
        "rows_after_text": len(rp.reference_widgets) - before_rows}
    res["drop_face"] = {"page": drop(rp.tab_pages["faceswap"].widget(), [look, notes]),
                        "page_text": os.path.basename(rp.faceswap_reference_edit.text())}
    rp.faceswap_reference_edit.clear()
    res["drop_face"]["field"] = drop(rp.faceswap_reference_edit, [ref_red_path(out_dir)])
    res["drop_face"]["field_text"] = os.path.basename(rp.faceswap_reference_edit.text())

    # Model menus: SDXL by default, fixed in Expand and Enhance details, Klein disabled while the
    # server lacks its files; with Klein each tab calls the Klein operation.
    order = list(rp.model_menus)
    res["model_menus"] = {"tabs": order,
                          "defaults": [rp.model_menus[k].currentData() for k in order],
                          "fixed": [k for k in order if not rp.model_menus[k].isEnabled()]}
    rp._models_listed((["a.safetensors"], [], [], ["flux-2-klein-4b-Q4_K_M.gguf",
                                                   "qwen_3_4b_fp4_flux2.safetensors",
                                                   "flux2-vae.safetensors"]), None)
    item = rp.model_menus["create"].model().item(1)
    res["model_menus"]["klein_item_missing"] = item.isEnabled()
    res["model_menus"]["klein_tooltip_missing"] = item.toolTip()
    rp._models_listed((["a.safetensors"], [], [], []), None)
    res["model_menus"]["klein_item_ready"] = rp.model_menus["create"].model().item(1).isEnabled()

    klein_ops = SimpleNamespace(**{k: Recorder(v) for k, v in vars(real_ops.klein).items()})
    roles_ops.klein = klein_ops
    from krita_atelier.workbench import nodes as wb_nodes
    photo = QImage(200, 160, QImage.Format_ARGB32)
    photo.fill(QColor(20, 120, 60))
    for yy in range(40, 120):
        for xx in range(50, 150):
            photo.setPixelColor(xx, yy, QColor(220, 200, 40))
    wb_nodes.add_paint_layer(roles_doc, roles_doc.rootNode(), "Photo", photo)
    roles_doc.refreshProjection()
    klein = {}
    sdxl_calls = len(roles_ops.generate.calls)
    rp.model_menus["create"].setCurrentIndex(1)
    rp.prompt_edit.setPlainText("un zorro en la nieve")
    rp.generate_button.click()
    process_events_until(lambda: bool(klein_ops.generate.calls))
    call = klein_ops.generate.calls[-1] if klein_ops.generate.calls else {}
    klein["generate"] = {"args": call.get("args", [])[:2],
                         "references": len(call.get("references", [])),
                         "error": rp.error_label.text()}
    klein["sdxl_generate_calls"] = len(roles_ops.generate.calls) - sdxl_calls
    rp.model_menus["modify"].setCurrentIndex(1)
    rp.modify_edit.setText("hazlo acuarela")
    rp.modify_button.click()
    process_events_until(lambda: bool(klein_ops.edit.calls))
    klein["modify_without_mark"] = {"call": "edit" if klein_ops.edit.calls else None,
                                    "args": (klein_ops.edit.calls[-1]["args"][:1]
                                             if klein_ops.edit.calls else [])}
    sel = Selection()
    sel.select(60, 50, 40, 30, 255)
    roles_doc.setSelection(sel)
    klein["remove_field_sdxl"] = rp.remove_what_edit.isEnabled()
    klein["remove_fill_sdxl"] = rp.remove_fill_check.isEnabled()
    rp.model_menus["remove"].setCurrentIndex(1)
    klein["remove_field_klein"] = rp.remove_what_edit.isEnabled()
    rp.remove_button.click()
    klein["remove_empty"] = {"error": rp.error_label.text(),
                             "calls": len(klein_ops.edit_marked.calls)}
    klein["describe_button_klein"] = rp.describe_marked_button.isEnabled()
    rp.llm_toggle.setChecked(True)
    seen = []
    rp._marked_describer = lambda png, client=None: seen.append(png[:8]) or "the yellow square"
    rp.remove_button.click()  # empty "What to remove" with the local model: named, then removed
    process_events_until(lambda: bool(klein_ops.edit_marked.calls))
    klein["auto_described"] = {"text": rp.remove_what_edit.text(),
                               "png": bool(seen) and seen[0] == b"\x89PNG\r\n\x1a\n",
                               "calls": len(klein_ops.edit_marked.calls)}
    rp.remove_what_edit.clear()
    roles_doc.setSelection(sel)  # the removal used the selection up: select again
    rp._marked_describer = lambda png, client=None: "the green bush"
    calls = len(klein_ops.edit_marked.calls)
    rp.describe_marked_button.click()  # the button only names it: nothing is removed
    process_events_until(lambda: rp.remove_what_edit.text() != "")
    klein["describe_button_click"] = {"text": rp.remove_what_edit.text(),
                                      "error": rp.error_label.text(),
                                      "calls": len(klein_ops.edit_marked.calls) - calls}
    rp.remove_what_edit.setText("the yellow square")
    rp.remove_button.click()
    process_events_until(lambda: bool(klein_ops.edit_marked.calls))
    marked = klein_ops.edit_marked.calls[-1] if klein_ops.edit_marked.calls else {"args": []}
    klein["remove"] = {"call": "edit_marked" if klein_ops.edit_marked.calls else None,
                       "kind": marked["args"][0] if marked["args"] else None,
                       "text": marked["args"][1] if len(marked["args"]) > 1 else None}
    # Fix limbs (People): Klein only, a mark or selection and how the limb should be
    llm_was = rp.llm_toggle.isChecked()
    rp.llm_toggle.setChecked(False)
    from krita_atelier.ui.panel import GROUPS
    rp.show_tab("limbs")
    limbs = {"group": next((g for g, keys in GROUPS if "limbs" in keys), None)}
    roles_doc.setSelection(Selection())
    rp.limbs_edit.clear()
    rp.limbs_button.click()
    limbs["empty"] = rp.error_label.text()
    rp.limbs_edit.setText("both arms raised above the head")
    rp.limbs_button.click()
    limbs["no_mask"] = rp.error_label.text()
    roles_doc.setSelection(sel)
    rp.limbs_button.click()
    process_events_until(lambda: bool(klein_ops.fix_limbs.calls))
    fixed = klein_ops.fix_limbs.calls[-1] if klein_ops.fix_limbs.calls else {"args": []}
    limbs["call"] = {"text": fixed["args"][0] if fixed["args"] else None,
                     "error": rp.error_label.text(),
                     "layers": [n for n in top_level(roles_doc) if n == "Fixed limbs"]}
    klein["limbs"] = limbs
    rp.llm_toggle.setChecked(llm_was)
    # Fill without naming: nothing is described and nothing needs to be written
    described = []
    rp._marked_describer = lambda png, client=None: described.append(1) or "a wrong name"
    klein["remove_fill_with_enabled"] = rp.remove_fill_with_edit.isEnabled()
    rp.remove_fill_check.setChecked(True)
    rp.remove_what_edit.clear()
    roles_doc.setSelection(sel)  # each removal uses the selection up
    calls = len(klein_ops.edit_marked.calls)
    cleaned = []
    real_cleanup = rp._ops.cleanup
    rp._ops.cleanup = lambda doc, selection, **kw: cleaned.append(
        {k: v for k, v in kw.items() if k in ("operation", "layer", "fill")}) or real_cleanup(
        doc, selection, **{k: v for k, v in kw.items()})
    rp.remove_button.click()
    process_events_until(lambda: rp._job is None)
    rp._ops.cleanup = real_cleanup
    klein["remove_fill"] = {"enabled": rp.remove_fill_check.isEnabled(),
                            "klein_calls": len(klein_ops.edit_marked.calls) - calls,
                            "cleaned": cleaned[-1] if cleaned else None,
                            "described": len(described)}
    # erase-v1 installed: Klein erases the mark, nothing named, MAT is not used
    from krita_atelier.comfyui import workflows as _wf
    rp._engine.loras = lambda: [_wf.ERASE_LORA]
    roles_doc.setSelection(sel)
    calls, cleaned[:] = len(klein_ops.edit_marked.calls), []
    rp.remove_button.click()
    process_events_until(lambda: rp._job is None)
    del rp._engine.loras
    erased = klein_ops.edit_marked.calls[-1] if len(klein_ops.edit_marked.calls) > calls else {}
    klein["remove_erase"] = {"klein_calls": len(klein_ops.edit_marked.calls) - calls,
                             "args": erased.get("args"), "fill": erased.get("fill"),
                             "cleaned": len(cleaned), "error": rp.error_label.text()}
    rp.remove_fill_with_edit.setText("  la pared beige ")
    roles_doc.setSelection(sel)
    calls = len(klein_ops.edit_marked.calls)
    rp.remove_button.click()
    process_events_until(lambda: len(klein_ops.edit_marked.calls) > calls)
    filled = klein_ops.edit_marked.calls[-1] if len(klein_ops.edit_marked.calls) > calls else {}
    klein["remove_fill_with"] = {"text": filled.get("args", [None, None])[1],
                                 "fill": filled.get("fill")}
    rp.remove_fill_with_edit.clear()
    rp.remove_fill_check.setChecked(False)
    # Add object with Klein takes the Light from menu (it used to ignore it)
    klein["light_menus"] = {"add": [rp.light_combo.itemData(i) for i in range(rp.light_combo.count())],
                            "integrate": [rp.integrate_light_combo.itemData(i)
                                          for i in range(rp.integrate_light_combo.count())]}
    # the earlier fake Klein layers are the flat colour the fake Klein paints: nothing would change
    hidden_for_add = [n for n in roles_doc.rootNode().childNodes()[1:] if n.visible()]
    for node in hidden_for_add:
        node.setVisible(False)
    roles_doc.refreshProjection()
    add_area = Selection()
    add_area.select(80, 50, 40, 70, 255)
    roles_doc.setSelection(add_area)
    rp.model_menus["add"].setCurrentIndex(1)
    rp.object_edit.setText("un robot plateado")
    rp.light_combo.setCurrentIndex(rp.light_combo.findData("behind"))
    calls = len(klein_ops.edit_marked.calls)
    step_hidden_before = rp.add_integrate_button.isHidden()
    rp.add_object_button.click()
    process_events_until(lambda: len(klein_ops.edit_marked.calls) > calls)
    process_events_until(lambda: rp._job is None)
    added = klein_ops.edit_marked.calls[-1] if len(klein_ops.edit_marked.calls) > calls else {}
    klein["add"] = {"args": added.get("args"), "light_from": added.get("light_from"),
                    "error": rp.error_label.text()}
    # Integrate it: the object Add just made goes into Integrate's mark, with its name and light
    from krita_atelier.operations import mark as step_marks
    step = {"hidden_before": step_hidden_before, "shown": not rp.add_integrate_button.isHidden()}
    rp.integrate_what_edit.clear()
    rp.add_integrate_button.click()
    integ_mark = step_marks.find_mark(roles_doc, "integrate")
    step.update({"mark": integ_mark is not None,
                 "centre": bytes(integ_mark.pixelData(100, 85, 1, 1))[3] if integ_mark else None,
                 "corner": bytes(integ_mark.pixelData(2, 2, 1, 1))[3] if integ_mark else None,
                 "what": rp.integrate_what_edit.text(), "object": rp.object_edit.text(),
                 "light": rp.integrate_light_combo.currentData(), "tab": rp._current_tab(),
                 "error": rp.error_label.text(), "result": rp.result_label.text()})
    rp.on_clear_mark("integrate")
    rp.integrate_layer_button.click()  # headless Krita has no active layer: a refusal
    step["no_layer"] = rp.error_label.text()
    klein["integrate_step"] = step
    rp.model_menus["add"].setCurrentIndex(0)
    for node in hidden_for_add:
        node.setVisible(True)
    roles_doc.refreshProjection()
    roles_doc.setSelection(Selection())
    rp.model_menus["techniques"].setCurrentIndex(1)
    rp.model_menus["faceswap"].setCurrentIndex(1)
    klein["strength_with_klein"] = {"enabled": rp.technique_strength.isEnabled(),
                                    "max": rp.technique_strength.maximum()}
    klein["sdxl_only_disabled"] = {"techniques": rp.technique_fidelity.isEnabled(),
                                   "modify": (rp.modify_strength.isEnabled(),
                                              rp.modify_strength.value(),
                                              rp.modify_strength.maximum()),
                                   "faceswap": rp.faceswap_restore_check.isEnabled()}
    # Klein paints a public-domain painter from a detail of their real painting (on by default)
    klein["paintings_klein"] = {"enabled": rp.technique_paintings.isEnabled(),
                                "checked": rp.technique_paintings.isChecked(),
                                "text": rp.technique_paintings.text()}
    rp.show_tab("techniques")
    for key, _weight in list(rp.catalog_picker.chosen()):
        rp.catalog_picker.unchoose(key)
    rp.catalog_picker.choose("vincent_van_gogh")
    from PyQt5.QtGui import QColor as _QColor, QImage as _QImage
    from krita_atelier.workbench import nodes as _nodes
    photo = _QImage(roles_doc.width(), roles_doc.height(), _QImage.Format_ARGB32)
    photo.fill(_QColor(120, 140, 160))
    for y in range(photo.height() // 3):  # one flat colour counts as an empty canvas
        for x in range(photo.width()):
            photo.setPixelColor(x, y, _QColor(200, 90, 40))
    canvas_layer = _nodes.add_paint_layer(roles_doc, roles_doc.rootNode(), "Painter photo", photo)
    roles_doc.refreshProjection()
    painted_calls = len(klein_ops.mix.calls)
    rp.mix_button.click()
    process_events_until(lambda: rp._job is None)
    for node in roles_doc.rootNode().childNodes():
        if node.name().startswith("Technique: ") or node is canvas_layer:
            node.remove()
    roles_doc.refreshProjection()
    call = klein_ops.mix.calls[-1] if len(klein_ops.mix.calls) > painted_calls else {}
    klein["painting_mix"] = {"use_paintings": call.get("use_paintings"), "error": rp.error_label.text(),
                             "result": rp.result_label.text()}
    rp.model_menus["techniques"].setCurrentIndex(0)
    klein["paintings_sdxl"] = rp.technique_paintings.isEnabled()
    klein["sdxl_again_enabled"] = rp.technique_fidelity.isEnabled()
    klein["strength_max_sdxl"] = rp.technique_strength.maximum()
    klein["people_model_after_toggle"] = rp.technique_people_model.isEnabled()
    res["klein_calls"] = klein

    # Integrate: its own tab and mark; SDXL by default, Klein from its menu.
    rp.model_menus["integrate"].setCurrentIndex(0)
    integ = Selection()
    integ.select(50, 40, 100, 80, 255)
    roles_doc.setSelection(integ)
    rp.show_tab("integrate")
    integ_res = {"area": rp.area_labels["integrate"].text(),
                 "mark_colour_button": "integrate" in rp.mark_buttons}
    rp.integrate_what_edit.clear()
    rp._marked_describer = lambda png, client=None: "the yellow square"
    rp.llm_toggle.setChecked(True)
    rp.integrate_describe_button.click()  # the local model names it; nothing is integrated
    process_events_until(lambda: rp.integrate_what_edit.text() != "")
    integ_res["describe_button"] = {"text": rp.integrate_what_edit.text(),
                                    "error": rp.error_label.text(),
                                    "calls": len(roles_ops.integrate.calls)}
    rp.integrate_what_edit.setText("a yellow box")
    rp.integrate_light_combo.setCurrentIndex(rp.integrate_light_combo.findData("right"))
    rp.integrate_colour.setValue(0.5)
    rp.integrate_strength.setValue(0.45)
    rp.integrate_button.click()
    process_events_until(lambda: bool(roles_ops.integrate.calls))
    process_events_until(lambda: rp._job is None)
    call = roles_ops.integrate.calls[-1] if roles_ops.integrate.calls else {}
    integ_res["sdxl"] = {"args": call.get("args"), "light_from": call.get("light_from"),
                         "contact_shadow": call.get("contact_shadow"),
                         "shadow_ticked": rp.integrate_shadow_check.isChecked(),
                         "colour": call.get("colour"), "strength": call.get("strength"),
                         "klein": call.get("klein"), "error": rp.error_label.text(),
                         "layers": [n for n in top_level(roles_doc) if n.startswith("Integrated")]}
    rp.model_menus["integrate"].setCurrentIndex(1)
    # with Klein the Strength is how much Klein changes: its own value, starting at 1
    integ_res["strength_with_klein"] = {"enabled": rp.integrate_strength.isEnabled(),
                                        "value": rp.integrate_strength.value(),
                                        "range": [rp.integrate_strength.minimum(),
                                                  rp.integrate_strength.maximum()]}
    rp.integrate_strength.setValue(0.7)
    roles_doc.setSelection(integ)
    rp.integrate_button.click()
    process_events_until(lambda: len(roles_ops.integrate.calls) == 2)
    process_events_until(lambda: rp._job is None)
    call = roles_ops.integrate.calls[-1]
    integ_res["klein"] = {"klein": call.get("klein"), "error": rp.error_label.text(),
                          "strength": call.get("strength")}
    rp.model_menus["integrate"].setCurrentIndex(0)
    integ_res["sdxl_strength_back"] = rp.integrate_strength.value()
    roles_doc.setSelection(integ)
    rp.integrate_what_edit.clear()  # empty with the local model on: named first, then integrated
    rp.integrate_button.click()
    process_events_until(lambda: len(roles_ops.integrate.calls) == 3)
    process_events_until(lambda: rp._job is None)
    integ_res["auto_described"] = {"args": roles_ops.integrate.calls[-1].get("args"),
                                   "text": rp.integrate_what_edit.text()}
    roles_doc.setSelection(Selection())
    rp.integrate_button.click()
    integ_res["no_area"] = rp.error_label.text()
    res["integrate_tab"] = integ_res

    # Remove clutter, in Landscape > Clean up the scene: find paints the cyan mark, Clean up fills it.
    from krita_atelier.operations import mark as mark_ops
    rp.show_tab("scene_cleanup")
    clean = {"ticked": {key: box.isChecked() for key, box in rp.cleanup_checks.items()},
             "area_before": rp.area_labels["cleanup"].text()}
    for key, box in rp.cleanup_checks.items():
        box.setChecked(key in ("poles", "signs"))
    asked = []

    def checker(png, keys, client=None):  # the local model sees poles, not signs
        asked.append((png[:8] == b"\x89PNG\r\n\x1a\n", list(keys)))
        return [key for key in keys if key == "poles"]
    rp._clutter_checker = checker
    rp.llm_toggle.setChecked(True)
    rp.cleanup_find_button.click()
    process_events_until(lambda: bool(roles_ops.cleanup_find.calls))
    process_events_until(lambda: rp._job is None)
    found = roles_ops.cleanup_find.calls[-1] if roles_ops.cleanup_find.calls else {}
    clean["asked"] = asked[:]
    clean["find"] = {"args": found.get("args"), "error": rp.error_label.text(),
                     "result": rp.result_label.text(),
                     "mark": mark_ops.find_mark(roles_doc, "cleanup") is not None,
                     "area": rp.area_labels["cleanup"].text()}
    rp.show_tab("remove")  # Remove, in Objects, keeps its own mark
    clean["find"]["remove_area"] = rp.area_labels["remove"].text()
    rp.show_tab("scene_cleanup")
    # what Find painted is listed piece by piece in the mark's panel; unticked, it leaves the mark
    mark_panel = rp.mark_panels["cleanup"]
    pieces = rp._mark_pieces.get("cleanup", [])
    clean["pieces"] = {"names": [n for n, _i in mark_panel.pieces("cleanup")],
                       "listed": mark_panel.pieces_list.count(),
                       "shown": not mark_panel.found_box.isHidden()}
    if pieces:
        px, py, pw, ph = pieces[0].box
        cx, cy = px + pw // 2, py + ph // 2
        node = mark_ops.find_mark(roles_doc, "cleanup")
        before = bytes(node.pixelData(cx, cy, 1, 1))[3]
        mark_panel.pieces_list.item(0).setCheckState(QtNs.Unchecked)
        out_alpha = bytes(mark_ops.find_mark(roles_doc, "cleanup").pixelData(cx, cy, 1, 1))[3]
        mark_panel.pieces_list.item(0).setCheckState(QtNs.Checked)
        back = bytes(mark_ops.find_mark(roles_doc, "cleanup").pixelData(cx, cy, 1, 1))[3]
        clean["pieces"]["alpha"] = [before, out_alpha, back]
        clean["pieces"]["result"] = rp.result_label.text()
    # points: + Point takes the green brush on a points layer; Find from points adds what SAM
    # finds there to the mark as one more piece; with no point it refuses
    from krita_atelier.operations import mask_points as points_ops
    from krita_atelier.workbench import mask_points as points_pure, nodes as points_nodes
    from PyQt5.QtGui import QColor as PColor, QImage as PImage
    pts = {}
    calls = len(roles_ops.points_find.calls)
    mark_panel.point_buttons["point_find"].click()
    process_events_until(lambda: rp._job is None)
    pts["none"] = rp.error_label.text()
    mark_panel.point_buttons["point_add"].click()
    layer = points_ops.find_layer(roles_doc)
    # headless Krita has no view: the active node cannot be read, the layer on top can
    pts["layer"] = layer is not None
    pts["top"] = [n.name() for n in roles_doc.rootNode().childNodes()][-2:]
    pts["placing"] = rp.result_label.text()
    dot = PImage(200, 160, PImage.Format_ARGB32)
    dot.fill(PColor(0, 0, 0, 0))
    for yy in range(75, 85):
        for xx in range(95, 105):
            dot.setPixelColor(xx, yy, PColor(*points_pure.POSITIVE))
    layer.setPixelData(points_nodes.bgra_bytes(dot), 0, 0, 200, 160)
    listed = mark_panel.pieces_list.count()
    mark_panel.point_buttons["point_find"].click()
    process_events_until(lambda: len(roles_ops.points_find.calls) > calls + 1)
    process_events_until(lambda: rp._job is None)
    pts["found"] = {"error": rp.error_label.text(), "result": rp.result_label.text(),
                    "added": mark_panel.pieces_list.count() - listed,
                    "last": mark_panel.pieces("cleanup")[-1][0],
                    "layer_left": points_ops.find_layer(roles_doc) is not None,
                    "centre": bytes(mark_ops.find_mark(roles_doc, "cleanup")
                                    .pixelData(100, 80, 1, 1))[3]}
    clean["points"] = pts
    calls = len(roles_ops.cleanup_find.calls)
    rp._clutter_checker = lambda png, keys, client=None: []
    rp.cleanup_find_button.click()  # the model sees none of them: SAM is not asked
    process_events_until(lambda: rp.result_label.text() == rp._t("cleanup_none_seen"))
    clean["none_seen"] = {"result": rp.result_label.text(),
                          "calls": len(roles_ops.cleanup_find.calls) - calls}

    def broken(png, keys, client=None):
        raise RuntimeError("model down")
    rp._clutter_checker = broken
    rp.cleanup_find_button.click()  # the model fails: every ticked kind is looked for
    process_events_until(lambda: len(roles_ops.cleanup_find.calls) > calls)
    process_events_until(lambda: rp._job is None)
    clean["check_failed"] = {"args": roles_ops.cleanup_find.calls[-1].get("args"),
                             "result": rp.result_label.text()}
    rp.llm_toggle.setChecked(False)
    asked.clear()
    rp._clutter_checker = checker
    rp.cleanup_find_button.click()  # the local model off: no check
    process_events_until(lambda: len(roles_ops.cleanup_find.calls) > calls + 1)
    process_events_until(lambda: rp._job is None)
    clean["model_off"] = {"args": roles_ops.cleanup_find.calls[-1].get("args"), "asked": len(asked)}
    clean["fills"] = [rp.cleanup_fill_combo.itemData(i) for i in range(rp.cleanup_fill_combo.count())]
    clean["fill_default"] = rp.cleanup_fill_combo.currentData()
    rp.cleanup_button.click()
    process_events_until(lambda: bool(roles_ops.cleanup.calls))
    process_events_until(lambda: rp._job is None)
    clean["fill_sent"] = roles_ops.cleanup.calls[-1].get("fill")
    clean["clean"] = {"error": rp.error_label.text(),
                      "layers": [n for n in top_level(roles_doc) if n.startswith("Cleaned")],
                      "mark_left": mark_ops.find_mark(roles_doc, "cleanup") is not None}
    clean["pieces_after_clean"] = mark_panel.pieces("cleanup")
    for box in rp.cleanup_checks.values():
        box.setChecked(False)
    calls = len(roles_ops.cleanup_find.calls)
    rp.cleanup_find_button.click()
    clean["no_category"] = {"error": rp.error_label.text(),
                            "calls": len(roles_ops.cleanup_find.calls) - calls}
    roles_doc.setSelection(None)
    calls = len(roles_ops.cleanup.calls)
    rp.cleanup_button.click()
    clean["no_area"] = {"error": rp.error_label.text(),
                        "calls": len(roles_ops.cleanup.calls) - calls}
    # Remove with Klein: the ticked kinds and the user's words, no mark; a Cleaned layer
    for key, box in rp.cleanup_checks.items():
        box.setChecked(key in ("cars", "poles"))
    rp.cleanup_other_edit.setText(" a red kiosk ")
    before = [n for n in top_level(roles_doc) if n.startswith("Cleaned")]
    rp.cleanup_klein_button.click()
    process_events_until(lambda: bool(roles_ops.cleanup_klein.calls))
    process_events_until(lambda: rp._job is None)
    call = roles_ops.cleanup_klein.calls[-1] if roles_ops.cleanup_klein.calls else {}
    clean["klein"] = {"args": call.get("args"), "error": rp.error_label.text(),
                      "added": len([n for n in top_level(roles_doc) if n.startswith("Cleaned")])
                      - len(before),
                      "primary": [rp.cleanup_klein_button.isDefault(), rp.cleanup_button.isDefault()],
                      "texts": [rp.cleanup_klein_button.text(), rp.cleanup_button.text()]}
    for box in rp.cleanup_checks.values():
        box.setChecked(False)
    rp.cleanup_other_edit.setText("  ")
    calls = len(roles_ops.cleanup_klein.calls)
    rp.cleanup_klein_button.click()
    clean["klein_nothing"] = {"error": rp.error_label.text(),
                              "calls": len(roles_ops.cleanup_klein.calls) - calls}
    res["cleanup_section"] = clean
    # Reduce noise: wavelet live after the first click; the AI refuses without its model
    rp.show_tab("denoise")
    denoised, real_denoise = [], roles_ops.denoise_apply
    roles_ops.denoise_apply = lambda doc, d: (denoised.append(d), real_denoise(doc, d))[1]
    dn_res = {"methods": [rp.denoise_method_combo.itemData(i)
                          for i in range(rp.denoise_method_combo.count())]}
    rp.denoise_button.click()
    dn_res["first"] = [n for n in top_level(roles_doc) if n == "Atelier denoise"] and \
        ["Noise reduction"]
    dn_res["error"] = rp.error_label.text()
    rp.denoise_slider.setValue(30)
    process_events_until(lambda: len(denoised) > 1, 2000)
    dn_res["live"] = [d.strength for d in denoised[1:]]
    rp.denoise_method_combo.setCurrentIndex(rp.denoise_method_combo.findData("ai"))
    rp.denoise_button.click()
    process_events_until(lambda: rp._job is None)
    dn_res["ai_error"] = rp.error_label.text()
    rp.denoise_remove_button.click()
    dn_res["removed"] = [rp.result_label.text(),
                         [n for n in top_level(roles_doc) if n == "Atelier denoise"]]
    rp.denoise_method_combo.setCurrentIndex(0)
    res["denoise_tab"] = dn_res
    # Sharpen: nothing until the button; then the controls redraw live; Remove; separation
    rp.show_tab("sharpen")
    sp = {"methods": [rp.sharpen_method_combo.itemData(i)
                      for i in range(rp.sharpen_method_combo.count())],
          "threshold_enabled_high_pass": rp.sharpen_sliders["threshold"].isEnabled()}
    sharpened, real_sharpen = [], roles_ops.sharpen_apply
    roles_ops.sharpen_apply = lambda doc, s: (sharpened.append(s), real_sharpen(doc, s))[1]
    calls = 0
    rp.sharpen_sliders["amount"].setValue(60)
    process_events_until(lambda: False, 400)
    sp["before_click"] = len(sharpened) - calls
    rp.sharpen_button.click()
    sp["first"] = len(sharpened) - calls
    sp["error"] = rp.error_label.text()
    rp.sharpen_method_combo.setCurrentIndex(rp.sharpen_method_combo.findData("unsharp"))
    rp.sharpen_sliders["amount"].setValue(70)
    process_events_until(lambda: len(sharpened) > calls + 1, 2000)
    process_events_until(lambda: False, 400)
    sp["live"] = len(sharpened) - calls - 1
    last = sharpened[-1]
    sp["live_arg"] = [last.method, last.amount, last.radius, last.threshold]
    sp["layers"] = [n for n in top_level(roles_doc) if n == "Atelier sharpen"]
    rp.sharpen_remove_button.click()
    sp["removed"] = (rp.result_label.text(),
                     [n for n in top_level(roles_doc) if n == "Atelier sharpen"])
    rp.separate_button.click()
    sp["separate"] = [n for n in top_level(roles_doc) if n == "Frequency separation"]
    for node in roles_doc.rootNode().childNodes():
        if node.name() == "Frequency separation":
            node.remove()
    res["sharpen_tab"] = sp
    # Remove with its shadow: off by default (the mark as it is); ticked, it grows to the shadow
    from krita import Selection as _RS
    post = _RS()
    post.select(80, 20, 20, 60, 255)
    roles_doc.setSelection(post)
    plain = rp._mask(roles_doc, "error_no_selection_remove", "remove")
    shadow_default = {"ticked": rp.remove_shadow_check.isChecked(),
                      "light_enabled": rp.remove_light_combo.isEnabled(),
                      "box": [plain.x(), plain.y(), plain.width(), plain.height()]}
    rp.remove_shadow_check.setChecked(True)
    rp.remove_light_combo.setCurrentIndex(rp.remove_light_combo.findData("left"))
    grown = rp._mask(roles_doc, "error_no_selection_remove", "remove")
    res["remove_shadow"] = {"default": shadow_default,
                            "light_enabled": rp.remove_light_combo.isEnabled(),
                            "grown": [grown.x(), grown.y(), grown.width(), grown.height()],
                            "calls": roles_ops.remove_with_shadow.calls[-1].get("args", [None])[-1:]}
    rp.remove_shadow_check.setChecked(False)
    roles_doc.setSelection(_RS())
    # Straighten, first in Photo: GeoCalib (the fake says roll 10) measures, then a layer
    rp.show_tab("straighten")
    rp.straighten_level_check.setChecked(False)
    rp.straighten_verticals_check.setChecked(False)
    rp.straighten_button.click()
    none_error = rp.error_label.text()
    rp.straighten_level_check.setChecked(True)
    rp.straighten_verticals_check.setChecked(True)
    rp.straighten_button.click()
    process_events_until(lambda: rp._job is None)
    filled = {"ticked": rp.straighten_fill_check.isChecked(), "error": rp.error_label.text(),
              "result": rp.result_label.text(),
              "layers": [n for n in top_level(roles_doc) if n.startswith("Straightened")]}
    rp.straighten_fill_check.setChecked(False)
    rp.straighten_button.click()
    process_events_until(lambda: rp._job is None)
    res["straighten_tab"] = {"none": none_error, "filled": filled, "error": rp.error_label.text(),
                             "result": rp.result_label.text()}
    # Flatten what is visible, below the tabs: one "Flat image" layer, from any section
    rp.show_tab("landscape")
    rp.flat_button.click()
    res["flat_button"] = {"error": rp.error_label.text(), "result": rp.result_label.text(),
                          "layers": [n for n in top_level(roles_doc) if n.startswith("Flat image")],
                          "calls": len(roles_ops.flatten_visible.calls),
                          "in_save_list": rp.save_image_combo.findData("Flat image") >= 0}
    # Flatten completely asks first: No leaves the document as it was, Yes leaves one layer
    asked_all = []
    rp._ask_flatten_all = lambda: asked_all.append(1) or False
    before = [n for n in top_level(roles_doc)]
    rp.flat_all_button.click()
    no = {"asked": len(asked_all), "same": [n for n in top_level(roles_doc)] == before,
          "calls": len(roles_ops.flatten_all.calls)}
    rp._added_layer = object()
    rp._ask_flatten_all = lambda: True
    rp.flat_all_button.click()
    res["flat_all_button"] = {
        "no": no, "error": rp.error_label.text(), "result": rp.result_label.text(),
        "layers": [n for n in top_level(roles_doc)], "calls": len(roles_ops.flatten_all.calls),
        "pieces": dict(rp._mark_pieces), "added": rp._added_layer,
        "integrate_hidden": rp.add_integrate_button.isHidden()}
    roles_doc.close()

    # Develop: Automatic fills the sliders and draws once; the sliders redraw live after a pause
    # (the same layers, only their filters change); Reset removes the group.
    dev_doc = new_document("develop-ui", 120, 80)
    dev_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                 for k, v in vars(real_ops).items()})
    applied = []

    def apply_recorder(doc, values, **kwargs):
        applied.append(dict(vars(values)))
        return real_ops.develop_apply(doc, values, **kwargs)

    dev_ops.develop_apply = apply_recorder
    dp = make_panel(dev_doc, PanelEngine(), ops=dev_ops)

    def develop_group():
        group = next((n for n in dev_doc.rootNode().childNodes()
                      if n.name() == "Atelier develop"), None)
        return None if group is None else [c.name() for c in group.childNodes() if c.visible()]

    def group_ids():
        group = next((n for n in dev_doc.rootNode().childNodes()
                      if n.name() == "Atelier develop"), None)
        return None if group is None else [str(c.uniqueId()) for c in group.childNodes()]

    develop = {"sliders": {k: [s.minimum(), s.maximum(), s.value()]
                           for k, s in dp.develop_sliders.items()},
               "has_apply": hasattr(dp, "develop_apply_button")}
    dp.develop_auto_button.click()
    develop["auto"] = {"values": {k: s.value() for k, s in dp.develop_sliders.items()},
                       "labels": {k: v.text() for k, v in dp.develop_values.items()},
                       "group": develop_group(), "result": dp.result_label.text(),
                       "error": dp.error_label.text(), "calls": len(dev_ops.develop_analyze.calls),
                       "draws": len(applied)}
    process_events_until(lambda: False, 400)  # no redraw is left pending by Automatic
    develop["auto"]["draws_after"] = len(applied)
    ids = group_ids()
    for key, slider in dp.develop_sliders.items():
        slider.setValue(0)
    dp.develop_sliders["shadows"].setValue(40)
    dp.develop_sliders["vibrance"].setValue(-20)
    develop["live_before_pause"] = len(applied) - develop["auto"]["draws_after"]
    process_events_until(lambda: len(applied) > develop["auto"]["draws_after"], 2000)
    process_events_until(lambda: False, 300)
    develop["live"] = {"group": develop_group(), "result": dp.result_label.text(),
                       "arg": applied[-1], "draws": len(applied) - develop["auto"]["draws_after"],
                       "same_layers": group_ids() == ids}
    dp.develop_reset_button.click()
    process_events_until(lambda: False, 300)
    develop["reset"] = {"group": develop_group(), "result": dp.result_label.text(),
                        "values": sorted({s.value() for s in dp.develop_sliders.values()}),
                        "labels": sorted({v.text() for v in dp.develop_values.values()}),
                        "draws": len(applied)}
    # an HDR look: Automatic then the look on top, as the sliders' starting point, drawn once
    from krita_atelier.imaging import tone as tone_mod
    draws = len(applied)
    looks = [dp.develop_hdr_combo.itemData(i) for i in range(dp.develop_hdr_combo.count())]
    index = dp.develop_hdr_combo.findData("dramatic")
    dp.develop_hdr_combo.setCurrentIndex(index)
    dp.develop_hdr_combo.activated.emit(index)
    expected = tone_mod.hdr_look("dramatic", real_ops.develop_analyze(dev_doc))
    develop["hdr"] = {"looks": looks, "values": {k: s.value() for k, s in dp.develop_sliders.items()},
                      "expected": {k: getattr(expected, k) for k in tone_mod.CONTROLS},
                      "draws": len(applied) - draws, "result": dp.result_label.text(),
                      "error": dp.error_label.text(), "group": develop_group()}
    # only in the selection: no selection is refused; with one, the group is built for it and
    # the right half of the photo stays as it was; unticked, the whole photo again
    from krita import Selection as _Selection
    def row_at(x):
        dev_doc.refreshProjection()
        dev_doc.waitForDone()
        return list(dev_doc.projection(x, 40, 1, 1).pixelColor(0, 0).getRgb()[:3])
    dp.develop_hdr_combo.setCurrentIndex(0)
    dp.develop_reset_button.click()
    process_events_until(lambda: False, 300)
    plain, plain_left = row_at(100), row_at(20)
    dev_doc.setSelection(None)
    dp.develop_zone_check.setChecked(True)
    zone = {"no_selection": dp.error_label.text(), "checked": dp.develop_zone_check.isChecked()}
    left = _Selection()
    left.select(0, 0, 60, 80, 255)
    dev_doc.setSelection(left)
    dp.develop_zone_check.setChecked(True)
    dp.develop_sliders["brightness"].setValue(60)
    process_events_until(lambda: False, 900)
    zone.update({"error": dp.error_label.text(), "button": dp.develop_zone_button.isEnabled(),
                 "left": row_at(20), "left_before": plain_left, "right": row_at(100),
                 "right_before": plain})
    # another selection (Detect's next object): the next slider move follows it, no button
    right = _Selection()
    right.select(60, 0, 60, 80, 255)
    dev_doc.setSelection(right)
    dp.develop_sliders["brightness"].setValue(70)
    process_events_until(lambda: False, 900)
    zone.update({"moved_left": row_at(20), "moved_right": row_at(100)})
    dp.develop_zone_check.setChecked(False)
    process_events_until(lambda: False, 300)
    zone.update({"whole_right": row_at(100), "button_off": dp.develop_zone_button.isEnabled()})
    dev_doc.setSelection(None)
    develop["zone"] = zone
    # Develop with Klein: the goals and the sliders go to Klein; the sliders are then set back
    # to zero (Detail stays: Klein's detail is not kept) and fine-tune its result live
    from krita_atelier.imaging import tone
    dp._develop_zone = None
    dp.develop_zone_check.blockSignals(True)
    dp.develop_zone_check.setChecked(False)
    dp.develop_zone_check.blockSignals(False)
    dp._set_develop_sliders(tone.Develop(shadows=40, detail=20))
    for key, box in dp.develop_klein_checks.items():
        box.setChecked(key == "sky")
    dp.develop_klein_button.click()
    process_events_until(lambda: bool(dev_ops.develop_klein.calls))
    process_events_until(lambda: dp._job is None)
    call = dev_ops.develop_klein.calls[-1] if dev_ops.develop_klein.calls else {}
    sent = call.get("develop")
    develop["klein"] = {"args": call.get("args"),
                        "sent": [sent.shadows, sent.detail] if sent is not None else None,
                        "error": dp.error_label.text(),
                        "values": {k: s.value() for k, s in dp.develop_sliders.items()},
                        "layers": top_level(dev_doc)[-2:],
                        "result": dp.result_label.text()}
    dp._set_develop_sliders(tone.Develop(detail=30))
    for box in dp.develop_klein_checks.values():
        box.setChecked(False)
    calls = len(dev_ops.develop_klein.calls)
    dp.develop_klein_button.click()
    develop["klein_nothing"] = {"error": dp.error_label.text(),
                                "calls": len(dev_ops.develop_klein.calls) - calls}
    res["develop_tab"] = develop
    dev_doc.close()

    # Smooth artifacts: Find paints the pink mark, Smooth fills it on a Smoothed layer.
    from krita import Krita
    from krita_atelier.workbench import nodes as _nodes
    from smooth import W as SW, H as SH, _picture as smooth_picture
    sm_doc = Krita.instance().createDocument(SW, SH, "smooth-ui", "RGBA", "U8", "", 72.0)
    for node in sm_doc.rootNode().childNodes():
        node.remove()
    _nodes.add_paint_layer(sm_doc, sm_doc.rootNode(), "Photo", smooth_picture())
    sm_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                for k, v in vars(real_ops).items()})
    sp = make_panel(sm_doc, PanelEngine(), ops=sm_ops)
    sp.show_tab("scene_cleanup")
    smooth_ui = {}
    sp.smooth_button.click()
    smooth_ui["no_area"] = {"error": sp.error_label.text(), "calls": len(sm_ops.smooth.calls)}
    sp.smooth_find_button.click()
    smooth_ui["find"] = {"result": sp.result_label.text(), "error": sp.error_label.text(),
                         "area": sp.area_labels["remove"].text() if "remove" in sp.area_labels else None,
                         "mark": any(n.name() == "Atelier mark: smooth"
                                     for n in sm_doc.rootNode().childNodes())}
    sp.smooth_button.click()
    smooth_ui["smooth"] = {"error": sp.error_label.text(),
                           "layers": top_level(sm_doc), "calls": len(sm_ops.smooth.calls)}
    res["smooth_section"] = smooth_ui
    sm_doc.close()

    # Portrait: Analyze lists the faces (a small one cannot be picked); picking one finds its
    # parts and shows them as masks; sliders are a preview; hiding the masks reads them back;
    # Apply bakes one layer; Discard leaves the photo.
    from PyQt5.QtCore import QByteArray, Qt as _Qt
    pt_doc = new_document("portrait-ui", 400, 400)
    pt_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                for k, v in vars(real_ops).items()})
    pp = make_panel(pt_doc, PanelEngine(), ops=pt_ops)
    pp.show_tab("portrait")

    def top_names(doc):
        return [n.name() for n in doc.rootNode().childNodes() if n.type() != "selectionmask"]

    def preview_shown(doc):
        group = next((n for n in doc.rootNode().childNodes() if n.name() == "Atelier face 1"), None)
        return [c.name() for c in group.childNodes() if c.visible()] if group else None

    portrait_ui = {"enabled_before": [b.isEnabled() for b in pp.portrait_boxes.values()]
                   + [pp.portrait_apply_button.isEnabled()]}
    pp.portrait_analyze_button.click()
    process_events_until(lambda: pp.portrait_list.count() > 0, 3000)
    item = pp.portrait_list.item(0)
    portrait_ui["analyzed"] = {"items": [pp.portrait_list.item(i).text()
                                         for i in range(pp.portrait_list.count())],
                               "enabled": bool(item.flags() & _Qt.ItemIsEnabled),
                               "result": pp.result_label.text(), "error": pp.error_label.text()}
    pp.on_portrait_pick(item)
    process_events_until(lambda: pp._portrait_parts is not None, 3000)
    portrait_ui["picked"] = {"enabled": [b.isEnabled() for b in pp.portrait_boxes.values()],
                             "masks_button": [pp.portrait_masks_button.isChecked(),
                                              pp.portrait_masks_button.text()],
                             "top": top_names(pt_doc), "result": pp.result_label.text(),
                             "error": pp.error_label.text(),
                             "edit_buttons": {p: b.text() for p, b in
                                              pp.portrait_edit_buttons.items()}}
    pp.portrait_sliders[("eyes", "brightness")][0].setValue(60)
    process_events_until(lambda: preview_shown(pt_doc), 2000)
    process_events_until(lambda: False, 300)
    portrait_ui["live"] = {"shown": preview_shown(pt_doc), "result": pp.result_label.text(),
                           "label": pp.portrait_sliders[("eyes", "brightness")][1].text(),
                           "top": top_names(pt_doc)}
    portrait_ui["palette"] = {"swatches": len(pp.tone_buttons.buttons()),
                              "lips": len(pp.lip_buttons.buttons()),
                              "strength": pp.tone_strength.value(),
                              "undertone": pp.tone_undertone_combo.currentData()}
    pp.tone_buttons.button(9).click()
    pp.lip_buttons.button(4).click()  # red
    process_events_until(lambda: False, 400)
    portrait_ui["toned"] = {"shown": preview_shown(pt_doc), "error": pp.error_label.text()}
    # realistic: Klein paints the tone once; moving the intensity afterwards does not call it
    real_calls = len(pt_ops.portrait_realistic_gains.calls)
    pp.tone_real_check.setChecked(True)
    process_events_until(lambda: len(pt_ops.portrait_realistic_gains.calls) > real_calls, 3000)
    process_events_until(lambda: "Skin tone (realistic)" in (preview_shown(pt_doc) or []), 3000)
    pp.tone_strength.setValue(70)
    process_events_until(lambda: False, 400)
    portrait_ui["realistic"] = {"calls": len(pt_ops.portrait_realistic_gains.calls) - real_calls,
                                "shown": preview_shown(pt_doc), "error": pp.error_label.text()}
    pp.tone_real_check.setChecked(False)
    process_events_until(lambda: False, 300)
    # hold to compare
    pp.portrait_compare_button.pressed.emit()
    compare_group = next(n for n in pt_doc.rootNode().childNodes() if n.name() == "Atelier face 1")
    pressed = compare_group.visible()
    pp.portrait_compare_button.released.emit()
    portrait_ui["compare"] = [pressed, compare_group.visible()]
    # hide the masks: they are read back (the version grows) and the preview stays
    version = pp._portrait_parts.version
    pp.portrait_masks_button.setChecked(False)
    process_events_until(lambda: False, 300)
    masks_group = next((n for n in pt_doc.rootNode().childNodes()
                        if n.name() == "Atelier face 1 masks"), None)
    portrait_ui["hidden"] = {"version": pp._portrait_parts.version - version,
                             "masks_visible": masks_group.visible() if masks_group else None,
                             "text": pp.portrait_masks_button.text(),
                             "shown": preview_shown(pt_doc)}
    pp.on_portrait_edit("lips")
    pp.portrait_erase_buttons["lips"].click()
    portrait_ui["erase"] = {"result": pp.result_label.text(),
                            "asked": pt_ops.portrait_edit_mask.calls[-1]["args"]}
    pp.on_portrait_edit("lips")
    portrait_ui["edit"] = {"result": pp.result_label.text(),
                           "masks_visible": masks_group.visible() if masks_group else None,
                           "asked": pt_ops.portrait_edit_mask.calls[-1]["args"],  # no view
                           # headless: Krita has no active node without a window
                           "error": pp.error_label.text()}
    pp.portrait_apply_button.click()
    portrait_ui["applied"] = {"top": top_names(pt_doc), "result": pp.result_label.text(),
                              "error": pp.error_label.text(),
                              "enabled": pp.portrait_apply_button.isEnabled(),
                              "slider": pp.portrait_sliders[("eyes", "brightness")][0].value()}
    # discard on a face picked again
    pp.on_portrait_pick(pp.portrait_list.item(0))
    process_events_until(lambda: pp._portrait_parts is not None, 3000)
    pp.portrait_sliders[("eyes", "brightness")][0].setValue(40)
    pp.portrait_sliders[("eyes", "saturation")][0].setValue(-10)
    process_events_until(lambda: False, 400)
    pp.portrait_touch_button.click()
    process_events_until(lambda: False, 300)
    portrait_ui["touch"] = {
        "sliders": {f"{part}.{control}": slider.value()
                    for (part, control), (slider, _l) in pp.portrait_sliders.items()
                    if slider.value()},
        "shown": preview_shown(pt_doc), "result": pp.result_label.text()}
    pp.portrait_discard_button.click()
    portrait_ui["discarded"] = {"top": top_names(pt_doc), "result": pp.result_label.text()}
    pt_doc.close()
    small_doc = new_document("portrait-small-ui", 200, 200)
    sp2 = make_panel(small_doc, PanelEngine(), ops=pt_ops)
    sp2.portrait_analyze_button.click()
    process_events_until(lambda: sp2.portrait_list.count() > 0, 3000)
    small_item = sp2.portrait_list.item(0)
    portrait_ui["small"] = {"text": small_item.text() if small_item else None,
                            "enabled": bool(small_item.flags() & _Qt.ItemIsEnabled)
                            if small_item else None, "result": sp2.result_label.text()}
    calls = len(pt_ops.portrait_parts.calls)
    if small_item:
        sp2.on_portrait_pick(small_item)
    portrait_ui["small"]["parts_calls"] = len(pt_ops.portrait_parts.calls) - calls
    small_doc.close()
    res["portrait_tab"] = portrait_ui

    # Landscape: Analyze shows the areas as masks; sliders and a new sky are a preview; Apply.
    from krita import Krita as _K
    from krita_atelier.workbench import nodes as _n
    import landscape as land_scene
    ls_doc = _K.instance().createDocument(land_scene.W, land_scene.H, "landscape-ui", "RGBA", "U8",
                                          "", 72.0)
    for node in ls_doc.rootNode().childNodes():
        node.remove()
    _n.add_paint_layer(ls_doc, ls_doc.rootNode(), "Photo", land_scene._picture())
    ls_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                for k, v in vars(real_ops).items()})
    lp = make_panel(ls_doc, PanelEngine(), ops=ls_ops)
    lp.show_tab("landscape")

    def land_shown():
        group = next((n for n in ls_doc.rootNode().childNodes() if n.name() == "Atelier landscape"),
                     None)
        return [c.name() for c in group.childNodes() if c.visible()] if group else None

    land = {"enabled_before": [b.isEnabled() for b in lp.landscape_boxes.values()],
            "llm": lp.llm_toggle.isChecked()}
    lp.landscape_analyze_button.click()
    process_events_until(lambda: lp._scene is not None, 3000)
    land["analyzed"] = {"areas": sorted(lp._scene.masks) if lp._scene else None,
                        "result": lp.result_label.text(), "error": lp.error_label.text(),
                        "enabled": [b.isEnabled() for b in lp.landscape_boxes.values()],
                        "top": top_names(ls_doc)}
    sky_combo, water_combo = lp.look_combos["sky"], lp.look_combos["water"]
    land["menus"] = {area: {"keys": [combo.itemData(i) for i in range(combo.count())],
                            "icons": sum(not combo.itemIcon(i).isNull()
                                         for i in range(combo.count()))}
                     for area, combo in lp.look_combos.items()}
    lp.landscape_sliders[("vegetation", "saturation")][0].setValue(60)
    process_events_until(lambda: land_shown(), 2000)
    process_events_until(lambda: False, 300)
    land["live"] = {"shown": land_shown(), "result": lp.result_label.text()}
    sky_combo.setCurrentIndex(sky_combo.findData("sunset"))
    sky_calls = len(ls_ops.landscape_paint_area.calls)
    lp.look_buttons["sky"].click()
    process_events_until(lambda: "New sky" in (land_shown() or []), 3000)
    land["sky"] = {"calls": len(ls_ops.landscape_paint_area.calls) - sky_calls,
                   "shown": land_shown(), "error": lp.error_label.text()}
    lp.look_buttons["sky"].click()  # the same sky again: no new painting
    process_events_until(lambda: False, 300)
    land["sky_again"] = len(ls_ops.landscape_paint_area.calls) - sky_calls
    water_combo.setCurrentIndex(water_combo.findData("whitecaps"))
    lp.look_buttons["water"].click()
    process_events_until(lambda: "New water" in (land_shown() or []), 3000)
    land["water"] = {"args": ls_ops.landscape_paint_area.calls[-1]["args"], "shown": land_shown()}
    lp.landscape_erase_buttons["water"].click()
    land["erase"] = {"text": lp.landscape_erase_buttons["water"].text(),
                     "asked": ls_ops.landscape_edit_mask.calls[-1]["args"],
                     "result": lp.result_label.text(),
                     "masks_button": lp.landscape_masks_button.isChecked()}
    lp.landscape_soften_buttons["sky"].click()
    land["soften"] = {"text": lp.landscape_soften_buttons["sky"].text(),
                      "asked": ls_ops.landscape_edit_mask.calls[-1]["args"],
                      "result": lp.result_label.text()}
    lp.landscape_edit_buttons["water"].click()
    land["add"] = {"text": lp.landscape_edit_buttons["water"].text(),
                   "asked": ls_ops.landscape_edit_mask.calls[-1]["args"],
                   "result": lp.result_label.text()}
    mp = lp.landscape_masks_panel
    mp.refine_combo.setCurrentIndex(mp.refine_combo.findData("water"))
    land["pieces"] = {"listed": [mp.pieces_list.item(i).text()
                                 for i in range(mp.pieces_list.count())],
                      "visible": not mp.found_box.isHidden()}
    mp.pieces_list.item(0).setCheckState(_Qt.Unchecked)
    land["piece_out"] = {"result": lp.result_label.text(), "error": lp.error_label.text(),
                         "included": [p.included for p in lp._scene.pieces["water"]]}
    mp.pieces_list.item(0).setCheckState(_Qt.Checked)
    mp.pick_button.click()
    land["picking"] = {"armed": sorted(lp._picking), "result": lp.result_label.text(),
                       "mode": ls_ops.landscape_edit_mask.calls[-1]["args"][-1]}
    from krita_atelier.operations import landscape as _land
    water_layer = _land.mask_layer(ls_doc, lp._scene, "water")
    sea = lp._scene.pieces["water"][1]
    sx, sy = sea.box[0] + sea.box[2] // 2, sea.box[1] + sea.box[3] // 2
    dab = bytearray(water_layer.pixelData(sx, sy, 3, 3))
    for i in range(3, len(dab), 4):
        dab[i] = 0
    water_layer.setPixelData(QByteArray(bytes(dab)), sx, sy, 3, 3)
    lp.landscape_masks_button.setChecked(False)
    process_events_until(lambda: False, 300)
    land["picked"] = {"result": lp.result_label.text(), "armed": sorted(lp._picking),
                      "listed": [mp.pieces_list.item(i).checkState() == _Qt.Checked
                                 for i in range(mp.pieces_list.count())],
                      "included": [p.included for p in lp._scene.pieces["water"]]}
    lp.landscape_masks_button.setChecked(True)
    refined, real_refine = [], ls_ops.mask_refine
    ls_ops.mask_refine = lambda *a: (refined.append(dict(a[4])), real_refine(*a))[1]
    mp.refine_combo.setCurrentIndex(mp.refine_combo.findData("water"))
    mp.refine_sliders["shift"][0].setValue(40)
    mp.refine_sliders["feather"][0].setValue(30)
    process_events_until(lambda: len(refined) > 0, 2000)
    process_events_until(lambda: False, 300)
    land["refine"] = {"calls": len(refined), "values": refined[-1] if refined else None,
                      "result": lp.result_label.text(), "error": lp.error_label.text(),
                      "bases": sorted(lp._refine_bases)}
    mp.refine_sliders["shift"][0].setValue(0)
    process_events_until(lambda: False, 400)
    land["refine_back"] = refined[-1] if refined else None
    mp.refine_reset_button.click()
    land["kept"] = {"bases": sorted(lp._refine_bases),
                    "sliders": [s.value() for s, _l in mp.refine_sliders.values()]}
    # Follow the photo: the water's mask through BiRefNet (recorded here; the operation has its
    # own Krita test), as a job; a refused one shows its message
    followed = []
    ls_ops.mask_follow = lambda doc, layer, rect, base, colour, engine=None, settings=None: (
        followed.append((layer.name(), len(base) == rect[2] * rect[3], tuple(colour))), base)[1]
    mp.refine_sliders["feather"][0].setValue(20)
    mp.follow_button.click()
    process_events_until(lambda: lp._job is None)
    land["follow"] = {"calls": followed, "result": lp.result_label.text(),
                      "error": lp.error_label.text(), "bases": sorted(lp._refine_bases),
                      "sliders": [s.value() for s, _l in mp.refine_sliders.values()],
                      "text": mp.follow_button.text()}

    def refuse(*a, **k):
        raise ValueError("BiRefNet is not installed in ComfyUI: see comfyui_nodes/atelier_birefnet")
    ls_ops.mask_follow = refuse
    mp.follow_button.click()
    process_events_until(lambda: lp._job is None)
    land["follow_missing"] = lp.error_label.text()
    lp.landscape_masks_button.setChecked(False)
    process_events_until(lambda: False, 300)
    land["hidden"] = {"version": lp._scene.version, "shown": land_shown()}
    # a clean up after the preview: the preview is drawn again with the cleaned layer under it
    from krita import Selection as _Sel
    draws = len(ls_ops.landscape_apply.calls)
    area = _Sel()
    area.select(10, 10, 20, 10, 255)
    ls_doc.setSelection(area)
    lp.show_tab("scene_cleanup")
    lp.cleanup_button.click()
    process_events_until(lambda: lp._job is None)
    process_events_until(lambda: len(ls_ops.landscape_apply.calls) > draws, 2000)
    order = top_names(ls_doc)
    land["clean_after"] = {"error": lp.error_label.text(),
                           "redrawn": len(ls_ops.landscape_apply.calls) > draws,
                           "cleaned_under": [n for n in order if n.startswith("Cleaned")] != [] and
                           order.index(next(n for n in order if n.startswith("Cleaned")))
                           < order.index("Atelier landscape")}
    ls_doc.setSelection(_Sel())
    lp.show_tab("landscape")
    lp.landscape_apply_button.click()
    land["applied"] = {"top": top_names(ls_doc), "result": lp.result_label.text(),
                       "enabled": lp.landscape_apply_button.isEnabled()}
    res["landscape_tab"] = land
    ls_doc.close()

    # Background: refused without a subject; removed over the selection; a gradient behind it.
    import background as bg_scene
    from krita import Selection as _BgSel
    from krita_atelier.export_names import untag as _untag_name

    def _untag_bg(name):
        return _untag_name(name)[0]
    bg_doc = bg_scene.photo_document("background-ui")
    bg_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                for k, v in vars(real_ops).items()})
    bp = make_panel(bg_doc, PanelEngine(), ops=bg_ops)
    bp.show_tab("background")
    back = {"sources": [bp.background_source_combo.itemData(i)
                        for i in range(bp.background_source_combo.count())],
            "colour_fields": [b.isEnabled() for b in bp.background_colour_buttons]}
    bp.background_remove_button.click()
    process_events_until(lambda: bp._job is None, 3000)
    back["no_subject"] = {"error": bp.error_label.text(),
                          "calls": len(bg_ops.background_remove.calls)}
    bg_sel = _BgSel()
    bg_sel.select(*bg_scene.SUBJECT, 255)
    bg_doc.setSelection(bg_sel)
    bp.background_remove_button.click()
    process_events_until(lambda: bp._job is None, 3000)
    back["removed"] = {"top": top_level(bg_doc), "result": bp.result_label.text(),
                       "error": bp.error_label.text(),
                       "photo_visible": next(n for n in bg_doc.rootNode().childNodes()
                                             if _untag_bg(n.name()) == "Photo").visible()}
    bp.background_source_combo.setCurrentIndex(bp.background_source_combo.findData("gradient"))
    back["gradient_fields"] = {"colours": [b.isEnabled() for b in bp.background_colour_buttons],
                               "photo": bp.background_photo_edit.isEnabled(),
                               "text": bp.background_text_edit.isEnabled()}
    bp.background_colours[0], bp.background_colours[1] = QColor(255, 0, 0), QColor(0, 0, 255)
    bp.background_light.setValue(0.3)
    bp.background_shadow_check.setChecked(False)
    bp.background_change_button.click()
    process_events_until(lambda: bp._job is None, 3000)
    call = bg_ops.background_change.calls[-1] if bg_ops.background_change.calls else {}
    from krita_atelier.export_names import untag as _untag
    new_bg = next((n for n in bg_doc.rootNode().childNodes()
                   if _untag(n.name())[0] == "New background"), None)
    back["changed"] = {"top": top_level(bg_doc), "error": bp.error_label.text(),
                       "light": call.get("light"), "shadow": call.get("shadow"),
                       "klein": call.get("klein"),
                       "top_pixel": list(bytes(new_bg.pixelData(5, 0, 1, 1))) if new_bg else None,
                       "bottom_pixel": list(bytes(new_bg.pixelData(5, bg_scene.H - 1, 1, 1)))
                       if new_bg else None}
    bp.background_source_combo.setCurrentIndex(bp.background_source_combo.findData("generated"))
    before = len(bg_ops.background_change.calls)
    bp.background_change_button.click()
    process_events_until(lambda: bp._job is None, 3000)
    back["no_text"] = {"error": bp.error_label.text(),
                       "calls": len(bg_ops.background_change.calls) - before}
    bp.background_source_combo.setCurrentIndex(bp.background_source_combo.findData("image"))
    bp.background_change_button.click()
    process_events_until(lambda: bp._job is None, 3000)
    back["no_photo"] = bp.error_label.text()
    res["background_tab"] = back
    bg_doc.close()

    # From another image: refused without another image, or without an object there; the
    # reference's selection lands in the picture in front, inside the picture's selection.
    import transfer as tr_scene
    tr_target = tr_scene.picture("transfer-picture")
    tr_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                for k, v in vars(real_ops).items()})
    tp = make_panel(tr_target, PanelEngine(), ops=tr_ops)
    tp.show_tab("transfer")
    trans = {}
    tp.refresh_transfer_sources()
    reference = None
    if tp.transfer_source_combo.count() == 0:
        tp.transfer_button.click()
        process_events_until(lambda: tp._job is None, 3000)
        trans["no_source"] = tp.error_label.text()
    reference = bg_scene.photo_document("transfer-reference")
    tp.refresh_transfer_sources()
    names = [tp.transfer_source_combo.itemText(i) for i in range(tp.transfer_source_combo.count())]
    trans["sources_have_reference"] = "transfer-reference" in names
    trans["sources_skip_front"] = "transfer-picture" not in names
    tp.transfer_source_combo.setCurrentIndex(names.index("transfer-reference"))
    tp.transfer_button.click()
    process_events_until(lambda: tp._job is None, 3000)
    trans["no_object"] = {"error": tp.error_label.text(), "calls": len(tr_ops.transfer.calls)}
    ref_sel = _BgSel()
    ref_sel.select(*bg_scene.SUBJECT, 255)
    reference.setSelection(ref_sel)
    box_sel = _BgSel()
    box_sel.select(10, 20, 100, 60, 255)
    tr_target.setSelection(box_sel)
    tp.transfer_button.click()
    process_events_until(lambda: tp._job is None, 3000)
    call = tr_ops.transfer.calls[-1] if tr_ops.transfer.calls else {}
    trans["brought"] = {"top": top_level(tr_target), "error": tp.error_label.text(),
                        "box": list(call.get("box") or []), "refine": call.get("refine"),
                        "result": tp.result_label.text()}
    res["transfer_tab"] = trans
    reference.close()
    tr_target.close()

    # Wardrobe, Hair and Expression: refused without words and for reducing words; the catalogue
    # phrases and the user's words go to the operation; the selection becomes the region.
    lk_doc = bg_scene.photo_document("looks-ui")
    lk_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                for k, v in vars(real_ops).items()})
    kp = make_panel(lk_doc, PanelEngine(), ops=lk_ops)
    looks_res = {"tabs": sorted(kp.look_widgets)}

    def _look_click(kind):
        kp.show_tab(kind)
        kp.look_widgets[kind].run_button.click()
        process_events_until(lambda: kp._job is None, 3000)
        return kp.error_label.text()
    looks_res["empty"] = {"error": _look_click("hair"), "calls": len(lk_ops.look_hair.calls)}
    ward = kp.look_widgets["wardrobe"]
    ward.details.setText("a red bikini")
    looks_res["reduces"] = {"error": _look_click("wardrobe"),
                            "calls": len(lk_ops.look_wardrobe.calls)}
    hw = kp.look_widgets["hair"]
    looks_res["hair_preview_none"] = {"text": hw.preview.text(),
                                      "pixmap": hw.preview.pixmap() is not None
                                      and not hw.preview.pixmap().isNull()}
    hw.choice.setCurrentIndex(hw.choice.findData("bob"))
    bob = hw.choice.findData("bob")
    looks_res["hair_preview"] = {
        "icons": sum(1 for i in range(1, hw.choice.count()) if not hw.choice.itemIcon(i).isNull()),
        "items": hw.choice.count() - 1, "none_icon": not hw.choice.itemIcon(0).isNull(),
        "bob_icon": not hw.choice.itemIcon(bob).isNull(),
        "size": [hw.preview.pixmap().width(), hw.preview.pixmap().height()]
        if hw.preview.pixmap() is not None else None,
        "tooltip": hw.preview.toolTip(),
        "wardrobe_icons": sum(1 for i in range(ward.choice.count())
                              if not ward.choice.itemIcon(i).isNull())}
    hw.colour.setCurrentIndex(hw.colour.findData("blonde"))
    hw.details.setText(" with a side part. ")
    hw.room.setValue(20)
    hw.variants.setValue(2)
    error = _look_click("hair")
    call = lk_ops.look_hair.calls[-1] if lk_ops.look_hair.calls else {}
    looks_res["hair"] = {"error": error, "args": call.get("args"), "room": call.get("room"),
                         "variants": call.get("variants"), "region": call.get("region"),
                         "top": top_level(lk_doc), "result": kp.result_label.text()}
    hw.colour.setCurrentIndex(hw.colour.findData("grey"))
    hw.choice.setCurrentIndex(0)
    hw.details.setText("")
    hw.variants.setValue(1)
    _look_click("hair")
    looks_res["colour_only"] = lk_ops.look_hair.calls[-1].get("args")
    hw.colour.setCurrentIndex(hw.colour.findData("ombre"))
    hw.choice.setCurrentIndex(hw.choice.findData("buzz_cut"))  # too short: the ombre is dropped
    looks_res["hair_coherence"] = {
        "buzz_colours": [hw.colour.itemData(i) for i in range(hw.colour.count())],
        "colour": hw.colour.currentData()}
    hw.colour.setCurrentIndex(hw.colour.findData("blue"))
    hw.choice.setCurrentIndex(hw.choice.findData("long_waves"))
    looks_res["hair_coherence"]["long_colours"] = [hw.colour.itemData(i)
                                                   for i in range(hw.colour.count())]
    looks_res["hair_coherence"]["kept"] = hw.colour.currentData()
    hw.choice.setCurrentIndex(0)
    hw.colour.setCurrentIndex(0)
    lk_sel = _BgSel()
    lk_sel.select(*bg_scene.SUBJECT, 255)
    lk_doc.setSelection(lk_sel)
    ew = kp.look_widgets["expression"]
    ew.choice.setCurrentIndex(ew.choice.findData("smile"))
    looks_res["intensity_default"] = {"value": ew.intensity.value(),
                                      "range": [ew.intensity.minimum(), ew.intensity.maximum()],
                                      "label": ew.intensity_label.text(),
                                      "tooltip": ew.intensity.toolTip(),
                                      "others": [kp.look_widgets[k].intensity is None
                                                 for k in ("wardrobe", "hair")]}
    error = _look_click("expression")
    call = lk_ops.look_expression.calls[-1] if lk_ops.look_expression.calls else {}
    looks_res["expression"] = {"error": error, "args": call.get("args"),
                               "region": call.get("region") is not None,
                               "has_room": "room" in call, "result": kp.result_label.text(),
                               "intensity": call.get("intensity")}
    ew.intensity.setValue(5)
    looks_res["intensity_strong_label"] = ew.intensity_label.text()
    _look_click("expression")
    looks_res["intensity_strong"] = lk_ops.look_expression.calls[-1].get("intensity")
    ew.intensity.setValue(3)
    # Emotion and eyes-and-mouth are two choices; an action that clashes is not offered.
    ew.choice.setCurrentIndex(ew.choice.findData("sad"))
    sad_actions = [ew.action.itemData(i) for i in range(ew.action.count())]
    ew.action.setCurrentIndex(ew.action.findData("look_left"))
    _look_click("expression")
    sad_call = lk_ops.look_expression.calls[-1]
    ew.choice.setCurrentIndex(ew.choice.findData("surprised"))  # look_left is still offered
    kept = ew.action.currentData()
    ew.action.setCurrentIndex(ew.action.findData("look_right"))
    ew.choice.setCurrentIndex(0)
    all_actions = [ew.action.itemData(i) for i in range(ew.action.count())]
    ew.action.setCurrentIndex(ew.action.findData("wink"))
    no_emotion = {"intensity_enabled": ew.intensity.isEnabled()}
    _look_click("expression")
    wink_call = lk_ops.look_expression.calls[-1]
    ew.choice.setCurrentIndex(ew.choice.findData("sad"))  # the wink is dropped
    looks_res["expression_coherence"] = {
        "emotions": [ew.choice.itemData(i) for i in range(ew.choice.count())],
        "sad_actions": sad_actions, "all_actions": all_actions,
        "sad": [sad_call.get("args"), sad_call.get("extra")], "kept_on_change": kept,
        "no_emotion": dict(no_emotion, args=wink_call.get("args"), extra=wink_call.get("extra")),
        "wink_dropped": ew.action.currentData(), "intensity_back": ew.intensity.isEnabled(),
        "placeholder": ew.details.placeholderText(), "action_label": ew.action.toolTip()}
    ew.action.setCurrentIndex(0)
    ew.choice.setCurrentIndex(ew.choice.findData("smile"))
    lk_doc.setSelection(None)
    ward.details.setText("")
    ward.garment.setCurrentIndex(ward.garment.findData("jacket"))
    garment_png = os.path.join(out_dir, "garment-ui.png")
    _garment = QImage(32, 32, QImage.Format_ARGB32)
    _garment.fill(QColor(200, 30, 30))
    _garment.save(garment_png, "PNG")
    ward.photo.setText(garment_png)
    error = _look_click("wardrobe")
    call = lk_ops.look_wardrobe.calls[-1] if lk_ops.look_wardrobe.calls else {}
    looks_res["wardrobe"] = {"error": error, "args": call.get("args"),
                             "garment": call.get("garment"),
                             "reference": call.get("reference") == garment_png,
                             "room": call.get("room")}
    # The looks follow the garment; a garment photo turns the outfit list off.
    ward.photo.setText("")
    ward.garment.setCurrentIndex(ward.garment.findData("clothes"))
    ward.choice.setCurrentIndex(ward.choice.findData("business_suit"))
    clothes_keys = [ward.choice.itemData(i) for i in range(ward.choice.count())]
    ward.garment.setCurrentIndex(ward.garment.findData("hat"))
    hat_keys = [ward.choice.itemData(i) for i in range(ward.choice.count())]
    ward.choice.setCurrentIndex(ward.choice.findData("fedora"))
    _look_click("wardrobe")
    hat_call = lk_ops.look_wardrobe.calls[-1]
    ward.photo.setText(garment_png)
    photo_state = {"choice_enabled": ward.choice.isEnabled()}
    _look_click("wardrobe")
    photo_call = lk_ops.look_wardrobe.calls[-1]
    ward.photo.setText("")
    looks_res["wardrobe_coherence"] = {
        "clothes": clothes_keys, "hat": hat_keys, "choice_back": ward.choice.isEnabled(),
        "hat_call": [hat_call.get("args"), hat_call.get("garment")],
        "photo": dict(photo_state, args=photo_call.get("args"))}
    ward.choice.setCurrentIndex(0)
    ward.garment.setCurrentIndex(ward.garment.findData("clothes"))
    ww = kp.look_widgets["wardrobe"]
    kp.show_tab("wardrobe")
    ww.who.click()
    from krita_atelier.operations import mark as _marks
    who_layer = _marks.find_mark(lk_doc, "who")
    looks_res["who"] = {"layer": who_layer.name() if who_layer is not None else None,
                        "buttons": [kp.look_widgets[k].who.text() for k in sorted(kp.look_widgets)],
                        "tooltip": ww.who.toolTip(), "busy": ww.who in kp.action_buttons}
    ww.who_clear.click()
    looks_res["who"]["cleared"] = _marks.find_mark(lk_doc, "who") is None
    res["looks_tab"] = looks_res
    hz_res = {}
    hm = kp.humanize_widgets
    kp.show_tab("humanize")
    hz_res["defaults"] = {"kind": hm.kind.currentData(),
                          "strengths": {k: sl.value() for k, sl in hm.strengths.items()},
                          "sliders_on": [k for k, sl in hm.strengths.items() if sl.isEnabled()],
                          "room": hm.room.value(),
                          "aspects": [k for k, box in hm.aspects.items() if box.isChecked()],
                          "keep": [k for k, box in hm.keep.items() if box.isChecked()]}
    hz_res["summary_50"] = hm.summary.text()
    hm.run_button.click()
    process_events_until(lambda: kp._job is None, 3000)
    hz_res["empty_error"] = kp.error_label.text()
    for slider in hm.strengths.values():
        slider.setValue(80)
    hz_res["summary_80"] = hm.summary.text()
    for box in hm.aspects.values():
        box.setChecked(False)
    hz_res["nothing_summary"] = hm.summary.text()
    hm.subject.setText(" dog ")
    for aspect in ("eyes", "limbs", "posture"):
        hm.aspects[aspect].setChecked(True)
    hm.strengths["posture"].setValue(30)  # each trait at its own strength
    hz_res["summary_each"] = hm.summary.text()
    hm.keep["ears"].setChecked(False)
    hm.variants.setValue(2)
    hm.run_button.click()
    process_events_until(lambda: kp._job is None, 3000)
    call = lk_ops.look_humanize.calls[-1] if lk_ops.look_humanize.calls else {}
    hz_res["error"] = kp.error_label.text()
    hz_res["call"] = {"args": call.get("args"), "kind": call.get("kind"),
                      "strength": call.get("strength"), "room": call.get("room"),
                      "medium": call.get("medium"),
                      "variants": call.get("variants"),
                      "enabled": list(call.get("enabled") or []), "keep": list(call.get("keep") or [])}
    hz_res["result"] = kp.result_label.text()
    hm.kind.setCurrentIndex(hm.kind.findData("object"))
    hm.subject.setText("teapot")
    hm.variants.setValue(1)
    hm.run_button.click()
    process_events_until(lambda: kp._job is None, 3000)
    call = lk_ops.look_humanize.calls[-1] if lk_ops.look_humanize.calls else {}
    hz_res["object"] = {"skin_enabled": hm.aspects["skin"].isEnabled(),
                        "legs_enabled": hm.aspects["legs"].isEnabled(),
                        "keep_enabled": any(b.isEnabled() for b in hm.keep.values()),
                        "call_kind": call.get("kind"), "enabled": list(call.get("enabled") or [])}
    hm.who.click()  # Humanize marks which animal or object to change, on the same mark
    hz_layer = _marks.find_mark(lk_doc, "who")
    hz_res["which"] = {"layer": hz_layer.name() if hz_layer is not None else None,
                       "button": hm.who.text(), "tooltip": hm.who.toolTip(),
                       "busy": hm.who in kp.action_buttons and hm.who_clear in kp.action_buttons}
    hm.who_clear.click()
    hz_res["which"]["cleared"] = _marks.find_mark(lk_doc, "who") is None

    # the word left empty: the local vision model names what each stroke points at, then it runs
    def stroke_who(x, y):
        node = _marks.ensure_mark(lk_doc, "who")
        node.setPixelData(QByteArray(bytes([0, 200, 0, 255]) * 36), x, y, 6, 6)
        lk_doc.refreshProjection()
    named, names = [], iter(["Orange cat", "grey cat", "dog", "cat", "teapot"])
    kp._subject_namer = lambda png, client=None, pointer="stroke": (
        named.append(pointer) or next(names))
    looked = []
    kp._medium_detector = lambda png, client=None: looked.append(len(png)) or (
        False, "pencil sketch")
    kp.llm_toggle.setChecked(True)
    hm.kind.setCurrentIndex(hm.kind.findData("animal"))
    stroke_who(30, 40)
    stroke_who(140, 40)
    hm.subject.setText("")
    before = len(lk_ops.look_humanize.calls)
    hm.run_button.click()
    process_events_until(lambda: kp._job is None and len(lk_ops.look_humanize.calls) > before,
                         5000)
    call = lk_ops.look_humanize.calls[-1] if len(lk_ops.look_humanize.calls) > before else {}
    hz_res["named"] = {"pointers": list(named), "field": hm.subject.text(),
                       "args": call.get("args"), "error": kp.error_label.text(),
                       "looked": bool(looked) and looked[0] > 0,
                       "medium": call.get("medium"), "result": kp.result_label.text(),
                       "mark_after": _marks.find_mark(lk_doc, "who") is not None}
    # a new stroke starts from zero: the model looks again instead of keeping "cat"
    stroke_who(140, 40)
    before = len(lk_ops.look_humanize.calls)
    hm.run_button.click()
    process_events_until(lambda: kp._job is None and len(lk_ops.look_humanize.calls) > before,
                         5000)
    call = lk_ops.look_humanize.calls[-1] if len(lk_ops.look_humanize.calls) > before else {}
    hz_res["named"]["again"] = {"args": call.get("args"), "named": len(named)}
    # a word the user wrote is theirs: it stays, and so does the mark, even right after the
    # model named something and that run stopped before Klein
    stroke_who(30, 40)
    kp._humanize_from_model = True
    hm.subject.setText("fox")
    hm.subject.textEdited.emit("fox")  # what typing sends
    before = len(lk_ops.look_humanize.calls)
    hm.run_button.click()
    process_events_until(lambda: kp._job is None and len(lk_ops.look_humanize.calls) > before,
                         5000)
    hz_res["named"]["typed"] = {"field": hm.subject.text(), "named": len(named),
                                "mark": _marks.find_mark(lk_doc, "who") is not None}
    _marks.clear_mark(lk_doc, "who")
    stroke_who(30, 40)
    stroke_who(140, 40)
    hm.subject.setText("")
    before = len(lk_ops.look_humanize.calls)
    hm.run_button.click()
    process_events_until(lambda: kp._job is None and bool(kp.error_label.text()), 5000)
    hz_res["named"]["kinds_error"] = kp.error_label.text()
    hz_res["named"]["kinds_ran"] = len(lk_ops.look_humanize.calls) > before

    def broken(png, client=None):
        raise RuntimeError("the vision model is down")
    kp._medium_detector = broken  # the vision model fails: Humanize runs without a style
    kp._subject_namer = lambda png, client=None, pointer="stroke": "cat"
    hm.subject.setText("")
    before = len(lk_ops.look_humanize.calls)
    hm.run_button.click()
    process_events_until(lambda: kp._job is None and len(lk_ops.look_humanize.calls) > before,
                         5000)
    call = lk_ops.look_humanize.calls[-1] if len(lk_ops.look_humanize.calls) > before else {}
    hz_res["named"]["unknown"] = {"ran": len(lk_ops.look_humanize.calls) > before,
                                  "medium": call.get("medium"), "result": kp.result_label.text()}
    hm.subject.setText("")
    kp.llm_toggle.setChecked(False)
    hm.run_button.click()
    process_events_until(lambda: kp._job is None, 3000)
    hz_res["named"]["model_off"] = kp.error_label.text()
    _marks.clear_mark(lk_doc, "who")
    res["humanize_tab"] = hz_res
    lk_doc.close()

    # Light Lab: a preset fills the controls; the controls make the setup; light layers, the
    # relight, before / after and the user's own presets (in a scratch config folder).
    li_doc = bg_scene.photo_document("light-ui")
    li_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection" else v
                                for k, v in vars(real_ops).items()})
    li_engine = PanelEngine()
    lip = make_panel(li_doc, li_engine, ops=li_ops,
                     config_path=os.path.join(out_dir, "light-config", "settings.json"))
    lip.show_tab("light")
    light_res = {"families": [lip.light_family_combo.itemData(i)
                              for i in range(lip.light_family_combo.count())],
                 "engines": [lip.light_engine_combo.itemData(i)
                             for i in range(lip.light_engine_combo.count())],
                 "regions": [lip.light_region_combo.itemData(i)
                             for i in range(lip.light_region_combo.count())]}
    lip.light_family_combo.setCurrentIndex(lip.light_family_combo.findData("studio"))
    lip.light_preset_combo.setCurrentIndex(lip.light_preset_combo.findData("loop"))
    light_res["loop_controls"] = [lip.light_direction_combo.currentData(),
                                  lip.light_elevation.value(), lip.light_intensity.value(),
                                  lip.light_fill_check.isChecked(), lip.light_rim_check.isChecked()]
    lip.light_direction_combo.setCurrentIndex(lip.light_direction_combo.findData("right"))
    lip.light_kelvin.setValue(3200)
    lip.light_fill_check.setChecked(False)
    lip.light_rim_check.setChecked(True)
    setup = lip.light_setup()
    light_res["setup"] = {"roles": [l.role for l in setup.lights],
                          "key": [setup.key().direction, setup.key().kelvin],
                          "rim": [setup.lights[-1].direction]}
    lip.light_region_combo.setCurrentIndex(lip.light_region_combo.findData("subject"))
    lip.light_run_button.click()
    process_events_until(lambda: lip._job is None, 3000)
    light_res["no_subject"] = {"error": lip.error_label.text(),
                               "calls": len(li_ops.light_layers.calls)}
    lip.light_region_combo.setCurrentIndex(lip.light_region_combo.findData("whole"))
    lip.light_depth_check.setChecked(False)
    lip.light_run_button.click()
    process_events_until(lambda: lip._job is None, 3000)
    call = li_ops.light_layers.calls[-1] if li_ops.light_layers.calls else {}
    light_res["layers"] = {"error": lip.error_label.text(), "region": call.get("region"),
                           "depth": call.get("depth"), "depth_calls": len(li_ops.light_depth.calls),
                           "top": top_level(li_doc), "result": lip.result_label.text()}
    lip.light_compare_button.click()
    light_res["before"] = [lip._light_last.visible(), lip.result_label.text()]
    lip.light_compare_button.click()
    light_res["after"] = [lip._light_last.visible(), lip.result_label.text()]
    lip.light_engine_combo.setCurrentIndex(lip.light_engine_combo.findData("klein"))
    lip.light_words_edit.setText("warm haze")
    lip.light_run_button.click()
    process_events_until(lambda: lip._job is None, 3000)
    call = li_ops.relight.calls[-1] if li_ops.relight.calls else {}
    light_res["relight"] = {"error": lip.error_label.text(), "args": call.get("args"),
                            "region": call.get("region"), "top": top_level(li_doc)}
    light_res["keep_enabled"] = [lip.light_keep_background_check.isEnabled()]
    lip.light_engine_combo.setCurrentIndex(lip.light_engine_combo.findData("iclight"))
    light_res["keep_enabled"].append(lip.light_keep_background_check.isEnabled())
    lip.light_keep_background_check.setChecked(True)
    lip.light_run_button.click()
    process_events_until(lambda: lip._job is None, 3000)
    call = li_ops.iclight_relight.calls[-1] if li_ops.iclight_relight.calls else {}
    light_res["iclight_missing"] = {"error": lip.error_label.text(),
                                    "keep": call.get("keep_background"), "top": top_level(li_doc)}
    li_engine.iclight_absent, li_engine.nodes = [], ["AtelierBiRefNet"]
    lip.light_run_button.click()
    process_events_until(lambda: lip._job is None, 3000)
    light_res["iclight"] = {"error": lip.error_label.text(), "top": top_level(li_doc),
                            "calls": len(li_ops.iclight_relight.calls)}
    # Coherence: a preset's mood goes once the light contradicts it; the gel replaces the colour
    # temperature; words only reach the AI engines and depth only the light layers.
    lip.light_family_combo.setCurrentIndex(lip.light_family_combo.findData("time"))
    lip.light_preset_combo.setCurrentIndex(lip.light_preset_combo.findData("sunset"))
    coherence = {"sunset_mood": lip.light_setup().mood}
    lip.light_kelvin.setValue(9000)
    coherence["cold_mood"] = lip.light_setup().mood
    lip.light_gel_check.setChecked(True)
    coherence["gel_kelvin"] = lip.light_kelvin.isEnabled()
    lip.light_gel_check.setChecked(False)
    coherence["kelvin_back"] = lip.light_kelvin.isEnabled()
    coherence["engines"] = {}
    for kind in ("layers", "klein", "iclight"):
        lip.light_engine_combo.setCurrentIndex(lip.light_engine_combo.findData(kind))
        coherence["engines"][kind] = [lip.light_words_edit.isEnabled(),
                                      lip.light_depth_check.isEnabled()]
    light_res["coherence"] = coherence
    lip.light_family_combo.setCurrentIndex(lip.light_family_combo.findData("studio"))
    lip.light_preset_combo.setCurrentIndex(lip.light_preset_combo.findData("loop"))
    lip.light_engine_combo.setCurrentIndex(lip.light_engine_combo.findData("iclight"))
    lip.light_direction_combo.setCurrentIndex(lip.light_direction_combo.findData("right"))
    lip.light_kelvin.setValue(3200)
    lip.light_save_name.setText(" my loop ")
    lip.light_save_button.click()
    light_res["saved"] = {"families": [lip.light_family_combo.itemData(i)
                                       for i in range(lip.light_family_combo.count())],
                          "family": lip.light_family_combo.currentData(),
                          "preset": lip.light_preset_combo.currentData(),
                          "kelvin": lip.light_kelvin.value(), "result": lip.result_label.text(),
                          "file": os.path.exists(os.path.join(out_dir, "light-config",
                                                              "light_presets.json"))}
    res["light_tab"] = light_res
    li_doc.close()

    # Wide layout: from WIDE_WIDTH the groups go to the left and the job column to the right.
    wide_doc = bg_scene.photo_document("wide-ui")
    wp = make_panel(wide_doc, PanelEngine())
    wp.show()

    def _layout_at(width):
        wp.resize(width, 900)
        process_events_until(lambda: wp.width() == width, 2000)
        wp.layout().activate()
        process_events_until(lambda: False, 200)
        tabs, side = wp.tabs.geometry(), wp._side.geometry()
        return {"wide": wp.wide, "west": wp.tabs.tabPosition() == wp.tabs.West,
                "side_right": side.x() >= tabs.x() + tabs.width(),
                "side_below": side.y() >= tabs.y() + tabs.height()}
    res["wide_layout"] = {"start": wp.wide, "wide": _layout_at(1300), "narrow": _layout_at(420)}
    wp.hide()
    wide_doc.close()

    # Line and Polygon in every mask panel; Polygon paints each closed polygon (a selection)
    # into the mark, until another tool is chosen
    from krita import Selection as _PSel
    poly_doc = new_document("polygon-ui", 120, 80)
    pp = make_panel(poly_doc, PanelEngine())
    pp.show_tab("remove")
    panel = pp.mask_panels["mark:remove"]
    poly = {"buttons": [panel.line_buttons["remove"].text(), panel.polygon_buttons["remove"].text()],
            "portrait": sorted(pp.mask_panels["portrait"].polygon_buttons) != [],
            "details": "details" in pp.mask_panels.get("mark:details",
                                                         SimpleNamespace(polygon_buttons={})
                                                         ).polygon_buttons}
    # each chip shows the colour its mask is painted in
    from krita_atelier.operations import mark as _cm
    from krita_atelier.workbench import face_parts as _cf, landscape as _cl
    def chip(kind, key):
        return pp.mask_panels[kind].chips[key].text()
    poly["chips"] = {
        **{op: ("#%02x%02x%02x" % _cm.mark_color(op)) in chip("mark:" + op, op)
           for op in ("remove", "replace", "modify", "add", "integrate", "cleanup", "smooth",
                      "details")},
        **{"portrait." + k: ("#%02x%02x%02x" % c) in chip("portrait", k)
           for k, c in _cf.MASK_COLOURS.items()},
        **{"landscape." + k: ("#%02x%02x%02x" % c) in chip("landscape", k)
           for k, c in _cl.MASK_COLOURS.items()}}
    before = _PSel()
    before.select(80, 5, 10, 10, 255)  # a selection already there (Detect's): not painted in
    poly_doc.setSelection(before)
    panel.polygon_buttons["remove"].click()
    poly["status"] = pp.result_label.text()
    process_events_until(lambda: False, 600)
    poly["old_selection_painted"] = (
        next((n for n in poly_doc.rootNode().childNodes() if n.name().startswith("Atelier mark")),
             None) is not None
        and bytes(next(n for n in poly_doc.rootNode().childNodes()
                       if n.name().startswith("Atelier mark")).pixelData(85, 10, 1, 1))[3] > 0)
    corner = _PSel()
    corner.select(10, 10, 20, 15, 255)
    poly_doc.setSelection(corner)
    process_events_until(lambda: False, 600)
    mark_layer = next(n for n in poly_doc.rootNode().childNodes() if n.name().startswith("Atelier mark"))
    poly["painted"] = bytes(mark_layer.pixelData(15, 15, 1, 1))[3]
    poly["outside"] = bytes(mark_layer.pixelData(60, 60, 1, 1))[3]
    poly["selection_left"] = poly_doc.selection() is not None  # deselected, not left empty
    panel.polygon_minus_buttons["remove"].click()  # Polygon −: the next polygon takes away
    cut = _PSel()
    cut.select(10, 10, 5, 15, 255)
    poly_doc.setSelection(cut)
    process_events_until(lambda: False, 600)
    poly["taken_away"] = bytes(mark_layer.pixelData(12, 15, 1, 1))[3]
    poly["still_there"] = bytes(mark_layer.pixelData(25, 15, 1, 1))[3]
    panel.line_buttons["remove"].click()  # another tool: a selection now is the user's own
    poly["line_status"] = pp.result_label.text()
    other = _PSel()
    other.select(70, 50, 10, 10, 255)
    poly_doc.setSelection(other)
    process_events_until(lambda: False, 600)
    poly["after_line"] = bytes(mark_layer.pixelData(75, 55, 1, 1))[3]
    kept = poly_doc.selection()
    poly["kept_selection"] = kept is not None and kept.width() > 0
    res["mask_polygon"] = poly
    poly_doc.close()

    # Back to photo: a tab of its own in Photo; "Only in the selection" needs a selection and
    # sends it as the zone; SDXL gets the photo settings, Klein its own operation
    from krita import Selection as _BSel
    from krita_atelier.operations import _krita as _bk, jobs as _bj
    from PyQt5.QtGui import QColor, QImage
    back_doc = new_document("back-to-photo-ui", 120, 80)
    photo_calls = []

    def fake_photo(doc, klein=None, **kwargs):
        photo_calls.append({"klein": klein is not None, "strength": kwargs.get("strength"),
                            "zone": None if kwargs.get("zone") is None
                            else [kwargs["zone"].width(), kwargs["zone"].height(),
                                  kwargs["zone"].pixelColor(10, 10).red(),
                                  kwargs["zone"].pixelColor(100, 70).red()],
                            "description": kwargs.get("description"),
                            "has_settings": kwargs.get("settings") is not None})
        image = QImage(120, 80, QImage.Format_ARGB32)
        image.fill(QColor(30, 200, 40))
        return _bj.OperationResult(layer=_bk.add_top_layer(doc, "Back to photo", image),
                                   recipe=None, recipe_path=None, warnings=[])

    back_ops = SimpleNamespace(**vars(real_ops))
    back_ops.to_photo = lambda doc, **kw: fake_photo(doc, **kw)
    back_ops.to_photo_klein = lambda doc, klein, **kw: fake_photo(doc, klein=klein, **kw)
    bp = make_panel(back_doc, PanelEngine(), ops=back_ops)
    bp.show_tab("photoreal")
    back = {"group": bp._group_of["photoreal"], "button": bp.photo_button.text(),
            "strength": [bp.photo_strength.minimum(), bp.photo_strength.maximum(),
                         bp.photo_strength.value()]}
    back_doc.setSelection(None)
    bp.photo_zone_check.setChecked(True)
    bp.photo_button.click()
    process_events_until(lambda: bp._job is None)
    back["no_selection"] = {"error": bp.error_label.text(), "calls": len(photo_calls)}
    corner = _BSel()
    corner.select(0, 0, 60, 40, 255)
    back_doc.setSelection(corner)
    bp.photo_strength.setValue(0.7)
    bp.photo_button.click()
    process_events_until(lambda: bp._job is None)
    back["sdxl"] = {"call": photo_calls[-1], "error": bp.error_label.text(),
                    "layers": top_level(back_doc)}
    bp.photo_zone_check.setChecked(False)
    bp.model_menus["photoreal"].setCurrentIndex(bp.model_menus["photoreal"].findData("klein"))
    bp._klein_missing = False
    bp.photo_button.click()
    process_events_until(lambda: bp._job is None)
    back["klein"] = {"call": photo_calls[-1], "error": bp.error_label.text(),
                     "improve_enabled": bp.photo_improve_button.isEnabled()}
    # three passes alternating from SDXL: SDXL, Klein, SDXL, a layer each
    back["alternate_at_one"] = bp.photo_alternate_check.isEnabled()  # 1 SDXL + 1 Klein
    bp.model_menus["photoreal"].setCurrentIndex(bp.model_menus["photoreal"].findData("sdxl"))
    bp.photo_passes.setValue(3)
    bp.photo_alternate_check.setChecked(True)
    calls = len(photo_calls)
    bp.photo_button.click()
    process_events_until(lambda: bp._job is None)
    back["passes"] = {"models": ["klein" if c["klein"] else "sdxl" for c in photo_calls[calls:]],
                      "layers": [n for n in top_level(back_doc) if n.startswith("Back to photo")],
                      "error": bp.error_label.text()}
    # nothing written in "What it shows": the local vision model describes the picture first
    # (subjects, colours, setting, light), the field shows it and Back to photo keeps it
    asked = []
    caption = "a red barn beside a green field under an orange sunset sky"
    dpp = make_panel(back_doc, PanelEngine(), ops=back_ops,
                     llm_client=lambda: FakeLlm(status="ready"),
                     photo_describer=lambda png, client=None: asked.append(png[:8]) or caption)
    process_events_until(lambda: dpp.llm_toggle.isChecked())
    dpp.show_tab("photoreal")
    dpp.model_menus["photoreal"].setCurrentIndex(dpp.model_menus["photoreal"].findData("klein"))
    dpp._klein_missing = False
    dpp.photo_edit.clear()
    calls = len(photo_calls)
    dpp.photo_button.click()
    process_events_until(lambda: len(photo_calls) > calls or bool(dpp.error_label.text()))
    process_events_until(lambda: dpp._job is None)
    back["described"] = {"asked": len(asked), "png": asked[0] == b"\x89PNG\r\n\x1a\n" if asked
                         else None, "field": dpp.photo_edit.text(),
                         "description": photo_calls[-1]["description"]
                         if len(photo_calls) > calls else None,
                         "error": dpp.error_label.text()}
    # the local model off: nothing is described, the photo goes as before
    dpp.llm_toggle.setChecked(False)
    dpp.photo_edit.clear()
    calls = len(photo_calls)
    dpp.photo_button.click()
    process_events_until(lambda: len(photo_calls) > calls or bool(dpp.error_label.text()))
    process_events_until(lambda: dpp._job is None)
    back["not_described"] = {"asked": len(asked), "description": photo_calls[-1]["description"]
                             if len(photo_calls) > calls else None}
    res["back_to_photo"] = back
    back_doc.setSelection(None)
    back_doc.close()

    # A mark's life: a job applies "Touch to remove" first, and once the mark is used up its
    # pieces and its Refine edge base are forgotten (a later slider move rewrote the old mark)
    from krita import Selection as _LSel
    from krita_atelier.operations import mark as _lm, _krita as _lk, jobs as _lj
    from PyQt5.QtGui import QColor as _LColor, QImage as _LImage
    life_doc = new_document("mark-life-ui", 120, 80)
    life_calls = []

    def fake_remove(doc, selection, **kwargs):
        life_calls.append(1)
        image = _LImage(120, 80, _LImage.Format_ARGB32)
        image.fill(_LColor(30, 200, 40))
        layer = _lk.add_top_layer(doc, "Removed object", image)
        _lm.consume(doc, "remove", selection)
        return _lj.OperationResult(layer=layer, recipe=None, recipe_path=None, warnings=[])

    life_ops = SimpleNamespace(**vars(real_ops))
    life_ops.remove = fake_remove
    lp2 = make_panel(life_doc, PanelEngine(), ops=life_ops)
    lp2.show_tab("remove")
    area = _LSel()
    area.select(10, 10, 40, 30, 255)
    life_doc.setSelection(area)
    lp2.selection_mark_buttons["remove"].click()
    kind = "mark:remove"
    lp2._refine_bases[(kind, "remove")] = b"old"  # Refine edge was used on this mark
    lp2._picking[(kind, "remove")] = b"base"  # Touch to remove was started on it
    applied = []
    real_apply = lp2._apply_picks
    lp2._apply_picks = lambda k: applied.append(k) or real_apply(k)
    lp2.remove_button.click()
    process_events_until(lambda: lp2._job is None)
    res["mark_life_area"] = lp2.area_labels["remove"].text()  # after the job, not stale
    res["mark_life"] = {"calls": len(life_calls), "applied": applied,
                        "mark_left": _lm.find_mark(life_doc, "remove") is not None,
                        "refine_left": [k for k in lp2._refine_bases if k[0] == kind],
                        "picking_left": [k for k in lp2._picking if k[0] == kind],
                        "error": lp2.error_label.text()}
    # a new mark from the selection starts Refine edge again from it
    life_doc.setSelection(area)
    lp2._refine_bases[(kind, "remove")] = b"old"
    lp2.selection_mark_buttons["remove"].click()
    res["mark_life"]["refine_after_new_mark"] = [k for k in lp2._refine_bases if k[0] == kind]
    # Klein Remove with no mark and no selection: said at once, no job started
    lp2.on_clear_mark("remove")
    life_doc.setSelection(None)
    lp2.model_menus["remove"].setCurrentIndex(lp2.model_menus["remove"].findData("klein"))
    lp2._klein_missing = False
    lp2.remove_what_edit.setText("a lamp")
    started = []
    real_busy = lp2._set_busy
    lp2._set_busy = lambda engine, name=None: (started.append(name) if engine is not None
                                               else None, real_busy(engine, name))[1]
    lp2.remove_button.click()
    process_events_until(lambda: lp2._job is None)
    lp2._set_busy = real_busy
    res["mark_life"]["klein_no_area"] = {"error": lp2.error_label.text(), "jobs": started}
    # the Finish subject belongs to its photo: on another photo (another size) it is forgotten,
    # and asking for it says "find the subject" instead of a size error
    from PyQt5.QtGui import QImage as _SImage
    other_doc = new_document("subject-other-ui", 60, 40)
    subject = _SImage(120, 80, _SImage.Format_Grayscale8)
    subject.fill(255)
    lp2._subject_mask = subject  # found on the 120 x 80 photo
    lp2._krita = lambda: FakeKrita(other_doc)
    lp2.show_tab("finish")
    lp2.colour_combo.setCurrentIndex(lp2.colour_combo.findData("per_object"))
    lp2.colour_button.click()
    res["subject_other_photo"] = {"error": lp2.error_label.text(),
                                  "forgotten": lp2._subject_mask is None}
    other_doc.close()
    life_doc.close()

    # One preparation for every free text (S2): Klein texts and SAM 3 concepts are prepared too,
    # the check shows whenever the model changed the text (any language), "Keep my text" runs
    # the user's words and is remembered, Improve follows the tab's model.
    prep_doc = new_document("prepare-all-ui", 120, 80)
    prep_ops = SimpleNamespace(**{k: Recorder(v) if callable(v) and k != "placement_from_selection"
                                  else v for k, v in vars(real_ops).items()})
    prep_ops.klein = SimpleNamespace(**{k: Recorder(v) for k, v in vars(real_ops.klein).items()})
    kind_llm = KindLlm()
    pa = make_panel(prep_doc, PanelEngine(), ops=prep_ops, llm_client=lambda: kind_llm)
    process_events_until(lambda: pa.llm_toggle.isChecked())
    pa._klein_missing = False
    prepared = {}

    def confirm(button):
        shown = process_events_until(lambda: not pa.translation_box.isHidden())
        box = {"shown": shown, "original": pa.translation_original.text(),
               "prepared": pa.translation_text.text()}
        if shown and button is not None:
            button.click()
        process_events_until(lambda: pa._job is None)
        return box

    pa.model_menus["modify"].setCurrentIndex(pa.model_menus["modify"].findData("klein"))
    pa.modify_edit.setText("hazlo acuarela")
    edits = len(prep_ops.klein.edit.calls)
    pa.modify_button.click()
    box = confirm(pa.use_translation_button)
    call = prep_ops.klein.edit.calls[-1] if len(prep_ops.klein.edit.calls) > edits else {}
    prepared["klein_spanish"] = dict(box, kinds=kind_llm.kinds[-1:], field=pa.modify_edit.text(),
                                     text=call.get("args", [None])[0])
    kind_llm.instruction = "make the whole picture deep blue"
    pa.modify_edit.setText("make it blue")
    edits, asked = len(prep_ops.klein.edit.calls), len(kind_llm.calls)
    pa.modify_button.click()
    box = confirm(getattr(pa, "keep_text_button", None))
    call = prep_ops.klein.edit.calls[-1] if len(prep_ops.klein.edit.calls) > edits else {}
    prepared["klein_keep"] = dict(box, field=pa.modify_edit.text(),
                                  asked=len(kind_llm.calls) - asked, text=call.get("args", [None])[0],
                                  notice_hidden=pa.notice_label.isHidden())
    edits, asked = len(prep_ops.klein.edit.calls), len(kind_llm.calls)
    pa.modify_button.click()  # the kept text is remembered: no second preparation, no check
    process_events_until(lambda: len(prep_ops.klein.edit.calls) > edits)
    process_events_until(lambda: pa._job is None)
    call = prep_ops.klein.edit.calls[-1] if len(prep_ops.klein.edit.calls) > edits else {}
    prepared["klein_keep_again"] = {"box_hidden": pa.translation_box.isHidden(),
                                    "asked": len(kind_llm.calls) - asked,
                                    "text": call.get("args", [None])[0]}
    # Improve follows the tab's model: Klein's instruction on Klein, SDXL's prompt on SDXL
    pa.model_menus["replace"].setCurrentIndex(pa.model_menus["replace"].findData("klein"))
    kind_llm.instruction = "replace it with a tall blue ceramic vase"
    pa.replace_edit.setText("un jarrón azul")
    pa.replace_improve_button.click()
    process_events_until(lambda: pa.replace_edit.text() != "un jarrón azul")
    prepared["improve_klein"] = {"field": pa.replace_edit.text(), "kinds": kind_llm.kinds[-1:]}
    pa.model_menus["replace"].setCurrentIndex(pa.model_menus["replace"].findData("sdxl"))
    pa.replace_edit.setText("un jarrón azul")
    pa.replace_improve_button.click()
    process_events_until(lambda: pa.replace_edit.text() != "un jarrón azul")
    prepared["improve_sdxl"] = {"field": pa.replace_edit.text(), "kinds": kind_llm.kinds[-1:]}
    # an English SDXL text the model rewrote is shown too (it used to run silently)
    from krita import Selection
    area = Selection()
    area.select(20, 20, 30, 30, 255)
    prep_doc.setSelection(area)
    pa.replace_edit.setText("a blue vase")
    replaces = len(prep_ops.replace.calls)
    pa.replace_button.click()
    box = confirm(pa.use_translation_button)
    call = prep_ops.replace.calls[-1] if len(prep_ops.replace.calls) > replaces else {}
    prepared["sdxl_english"] = dict(box, enhanced=getattr(call.get("enhanced"), "positive", None))
    prep_doc.setSelection(Selection())
    # a SAM 3 concept: Find subject looks for the English noun phrase
    pa.subject_edit.setText("camisa azul")
    finds = len(prep_ops.find_subject.calls)
    pa.find_subject_button.click()
    box = confirm(pa.use_translation_button)
    call = prep_ops.find_subject.calls[-1] if len(prep_ops.find_subject.calls) > finds else {}
    prepared["concept"] = dict(box, kinds=kind_llm.kinds[-1:], field=pa.subject_edit.text(),
                               text=call.get("args", [None])[0])
    # the look details go to Klein prepared
    kind_llm.instruction = "with a side part"
    hair = pa.look_widgets["hair"]
    hair.choice.setCurrentIndex(max(1, hair.choice.findData("bob")))
    hair.details.setText("con raya al costado")
    looks = len(prep_ops.look_hair.calls)
    pa.on_look("hair")
    box = confirm(pa.use_translation_button)
    call = prep_ops.look_hair.calls[-1] if len(prep_ops.look_hair.calls) > looks else {}
    prepared["look_details"] = dict(box, kinds=kind_llm.kinds[-1:],
                                    words=(call.get("args") or [None])[0])
    # Create and Painters and styles on Klein: the prompt and the description are prepared too
    kind_llm.instruction = "a fox in the snow at dawn"
    pa.model_menus["create"].setCurrentIndex(pa.model_menus["create"].findData("klein"))
    pa.prompt_edit.setPlainText("un zorro en la nieve al amanecer")
    gens = len(prep_ops.klein.generate.calls)
    pa.on_generate()
    box = confirm(pa.use_translation_button)
    call = prep_ops.klein.generate.calls[-1] if len(prep_ops.klein.generate.calls) > gens else {}
    prepared["klein_create"] = dict(box, kinds=kind_llm.kinds[-1:],
                                    about=kind_llm.calls[-1][-1]["content"],
                                    prompt=(call.get("args") or [None])[0])
    kind_llm.instruction = "a woman in a red dress by a window"
    pa.model_menus["techniques"].setCurrentIndex(pa.model_menus["techniques"].findData("klein"))
    pa.catalog_picker.choose("vincent_van_gogh")
    pa.technique_description_edit.setText("una mujer con vestido rojo junto a la ventana")
    mixes = len(prep_ops.klein.mix.calls)
    pa.on_mix()
    box = confirm(pa.use_translation_button)
    call = prep_ops.klein.mix.calls[-1] if len(prep_ops.klein.mix.calls) > mixes else {}
    prepared["klein_mix"] = dict(box, kinds=kind_llm.kinds[-1:],
                                 about=kind_llm.calls[-1][-1]["content"],
                                 description=call.get("description"))
    # with the local model off nothing is prepared: Klein reads the words as written
    pa.llm_toggle.setChecked(False)
    pa.modify_edit.setText("hazlo sepia")
    edits, asked = len(prep_ops.klein.edit.calls), len(kind_llm.calls)
    pa.modify_button.click()
    process_events_until(lambda: len(prep_ops.klein.edit.calls) > edits)
    process_events_until(lambda: pa._job is None)
    call = prep_ops.klein.edit.calls[-1] if len(prep_ops.klein.edit.calls) > edits else {}
    prepared["model_off"] = {"asked": len(kind_llm.calls) - asked,
                             "box_hidden": pa.translation_box.isHidden(),
                             "text": call.get("args", [None])[0]}
    prepared["keep_label"] = getattr(pa, "keep_text_button", None) and pa.keep_text_button.text()
    res["prepare_all"] = prepared
    prep_doc.close()

    # The docker wraps the panel.
    from krita_atelier.ui import docker
    dock = docker.AtelierDocker()
    res["docker"] = {"title": dock.windowTitle(), "panel": type(docker.find_panel(dock)).__name__}

    # another photo in front: its free texts start empty; back to the first, its own texts return;
    # the seed, the save folder and the settings are not the photo's and stay
    sw_a, sw_b = bg_scene.photo_document("switch-a"), bg_scene.photo_document("switch-b")
    sw_krita = FakeKrita(sw_a)
    swp = make_panel(sw_a, PanelEngine(), krita=lambda: sw_krita)
    swp.on_active_document()

    def sw_texts():
        return {"prompt": swp.prompt_edit.toPlainText(), "remove": swp.remove_what_edit.text(),
                "subject": swp.humanize_widgets.subject.text(),
                "details": swp.look_widgets["wardrobe"].details.text(),
                "light": swp.light_words_edit.text(), "seed": swp.seed_edit.text(),
                "folder": swp.save_folder_edit.text(), "url": swp.settings_url.text(),
                "spin": swp.humanize_widgets.strengths["eyes"].value()}
    swp.prompt_edit.setPlainText("a red boat")
    swp.remove_what_edit.setText("lamp post")
    swp.humanize_widgets.subject.setText("cat")
    swp.look_widgets["wardrobe"].details.setText("blue coat")
    swp.light_words_edit.setText("warm sunset")
    swp.seed_edit.setText("42")
    swp.save_folder_edit.setText("/tmp/atelier-out")
    swp.humanize_widgets.strengths["eyes"].setValue(75)
    url = swp.settings_url.text()
    swp.on_active_document()  # the same photo again (another view): nothing changes
    same = sw_texts()
    sw_krita.doc = sw_b
    swp.on_active_document()
    new = sw_texts()
    swp.prompt_edit.setPlainText("a castle")
    sw_krita.doc = sw_a
    swp.on_active_document()
    back = sw_texts()
    sw_krita.doc = sw_b
    swp.on_active_document()
    res["switch"] = {"same": same, "new": new, "back": back, "back_b": sw_texts()["prompt"],
                     "url": url}
    dock.canvasChanged(None)  # Krita's call when the image in front changes: no error
    sw_a.close()
    sw_b.close()
    doc.close()
    return res


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f, default=str)
