"""Headless check (run with scripts/krita-headless.sh): progress reporting, the "Atelier mark"
brush layer, and remove / replace / modify driven by it, directly and through the docker panel,
with fake engines. Writes the observed effects as JSON to $ATELIER_RESULT."""
import json
import os
import traceback

from operations_fake import FakeEngine, new_document, recipes, snapshot, tree
from ui_panel import PanelEngine, buttons_enabled, make_panel, top_level

L_SHAPE = ((40, 40, 80, 16), (40, 40, 16, 80))  # painted strokes: bbox 40..120, (100, 100) unpainted
INSIDE, BBOX_ONLY = (48, 100), (100, 100)


def paint_l(node):
    """Paint the L shape on the mark like a brush would (opaque red pixels)."""
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    for x, y, w, h in L_SHAPE:
        img = QImage(w, h, QImage.Format_ARGB32)
        img.fill(QColor(230, 30, 30))
        node.setPixelData(nodes.bgra_bytes(img), x, y, w, h)


def mask_values(layer):
    mask = layer.childNodes()[0]
    return {"name": mask.name(), "type": mask.type(),
            "inside": bytes(mask.pixelData(*INSIDE, 1, 1))[0],
            "bbox_only": bytes(mask.pixelData(*BBOX_ONLY, 1, 1))[0]}


def events_of(events):
    return [[e.stage, e.index, e.count, e.value, e.maximum] for e in events]


class MarkWatchEngine(FakeEngine):
    """Records whether the mark was visible whenever an image was uploaded."""

    def __init__(self, doc):
        super().__init__()
        self.doc, self.mark_visible_at_upload, self.fail = doc, [], False

    def upload(self, path, name=None):
        from krita_atelier.operations import mark
        node = mark.find_mark(self.doc)
        self.mark_visible_at_upload.append(node.visible() if node is not None else None)
        return super().upload(path, name)

    def run(self, graph, timeout=600, progress=None):
        if self.fail:
            raise RuntimeError("engine failed")
        return super().run(graph, timeout, progress)


def operations(out_dir):
    from krita import Krita, Selection
    from krita_atelier.operations import mark
    from krita_atelier.operations.add_object import add_object
    from krita_atelier.operations.generate import generate
    from krita_atelier.operations.jobs import OperationSettings
    from krita_atelier.operations.modify_area import modify
    from krita_atelier.operations.remove_object import remove
    from krita_atelier.operations.replace_object import replace

    settings = OperationSettings(steps=3)
    res = {}
    doc = new_document("mark-ops", 200, 160)
    kra = os.path.join(out_dir, "mark.kra")
    doc.saveAs(kra)
    doc.waitForDone()
    engine = MarkWatchEngine(doc)

    events = []
    generate(doc, "a quiet harbour", seed=1, engine=engine, settings=settings, on_progress=events.append)
    res["generate_events"] = events_of(events)
    events = []
    add_object(doc, "a small ferret", feet_x=100, feet_y=150, height=60, seed=2, engine=engine,
               settings=settings, on_progress=events.append)
    res["add_object_events"] = events_of(events)
    res["overall_last_step_of_refine"] = next(e.overall() for e in events if e.stage == "refine" and e.value == 3)

    node = mark.ensure_mark(doc)
    res["mark_created"] = {"top": top_level(doc)[-1], "opacity": node.opacity(), "visible": node.visible(),
                           "active": doc.activeNode().name() if doc.activeNode() else None,
                           "empty_mask": mark.mask_selection(doc) is None}
    paint_l(node)
    sel = mark.mask_selection(doc)
    res["mark_selection"] = [sel.x(), sel.y(), sel.width(), sel.height()]

    before, uploads = snapshot(doc), len(engine.mark_visible_at_upload)
    events = []
    result = remove(doc, sel, seed=3, engine=engine, settings=settings, on_progress=events.append)
    res["remove"] = {"layer": result.layer.name(), "mask": mask_values(result.layer),
                     "events": events_of(events), "mark_gone_after": mark.find_mark(doc) is None,
                     "mark_visible_at_upload": engine.mark_visible_at_upload[uploads:],
                     "unchanged": all(snapshot(doc).get(k) == v for k, v in before.items() if k != mark.MARK_LAYER),
                     "top_level": top_level(doc)}
    res["hidden_mark_not_used"] = mark.mask_selection(doc) is None

    rect = Selection()
    rect.select(10, 10, 30, 20, 255)
    doc.setSelection(rect)
    fallback = mark.mask_selection(doc)
    res["selection_fallback"] = [fallback.x(), fallback.y(), fallback.width(), fallback.height()]
    doc.setSelection(Selection())

    node = mark.ensure_mark(doc)  # after a successful job the next mark starts empty
    res["mark_fresh"] = {"count": sum(1 for n in doc.rootNode().childNodes() if n.name() == mark.MARK_LAYER),
                         "top": top_level(doc)[-1], "visible": node.visible(),
                         "painted": mark.mark_selection(doc) is not None}
    paint_l(node)
    before, graphs = snapshot(doc), len(engine.graphs)
    result = replace(doc, mark.mask_selection(doc), "a blue ceramic vase", seed=4, engine=engine,
                     settings=settings)
    graph = engine.graphs[graphs]
    res["replace"] = {"layer": result.layer.name(), "mask": mask_values(result.layer),
                      "denoise": graph["inputs"]["KSampler"]["denoise"],
                      "masked_fill": "INPAINT_MaskedFill" in graph["types"], "prompt": graph["prompts"][0],
                      "mark_gone_after": mark.find_mark(doc) is None,
                      "unchanged": all(snapshot(doc).get(k) == v for k, v in before.items() if k != mark.MARK_LAYER)}
    res["replace_empty_prompt"] = _error(lambda: replace(doc, sel, "  ", engine=engine, settings=settings))

    paint_l(mark.ensure_mark(doc))
    before, graphs = snapshot(doc), len(engine.graphs)
    result = modify(doc, mark.mask_selection(doc), "make it golden", strength=0.4, seed=5, engine=engine,
                    settings=settings)
    graph = engine.graphs[graphs]
    res["modify"] = {"layer": result.layer.name(), "mask": mask_values(result.layer),
                     "denoise": graph["inputs"]["KSampler"]["denoise"],
                     "masked_fill": "INPAINT_MaskedFill" in graph["types"], "prompt": graph["prompts"][0],
                     "mark_gone_after": mark.find_mark(doc) is None,
                     "unchanged": all(snapshot(doc).get(k) == v for k, v in before.items() if k != mark.MARK_LAYER)}
    res["modify_bad_strength"] = _error(lambda: modify(doc, sel, "x", strength=1.0, engine=engine,
                                                       settings=settings))

    paint_l(mark.ensure_mark(doc))
    layers, engine.fail = top_level(doc), True
    res["failure"] = {"error": _error(lambda: remove(doc, mark.mask_selection(doc), engine=engine,
                                                     settings=settings)),
                      "mark_visible": mark.find_mark(doc).visible(),
                      "mark_still_painted": mark.mark_selection(doc) is not None,
                      "layers_unchanged": top_level(doc) == layers}
    engine.fail = False

    res["recipes"] = {r["operation"]: r["params"] for r in recipes(kra) if r["operation"] in ("replace", "modify")}
    res["recipe_prompts"] = {r["operation"]: r["user_prompt"] for r in recipes(kra)
                             if r["operation"] in ("replace", "modify")}
    res["brush"] = mark.activate_brush(Krita.instance(), doc)
    action = Krita.instance().action(mark.BRUSH_TOOL)
    res["brush_action_checked"] = action.isChecked() if action is not None else None
    res["brush_fake_view"] = _brush_with_fake_view(doc)
    from krita import ManagedColor, View
    res["brush_api"] = {"setBrushSize": hasattr(View, "setBrushSize"),
                        "setForeGroundColor": hasattr(View, "setForeGroundColor"),
                        "fromQColor": hasattr(ManagedColor, "fromQColor")}
    res["clear"] = [mark.clear_mark(doc), mark.find_mark(doc) is None, mark.clear_mark(doc)]
    doc.close()
    return res


def _brush_with_fake_view(doc):
    """activate_brush against a stand-in window/view (headless Krita has none): the tool action
    is triggered, and the view gets a red ManagedColor and the brush size."""
    from krita_atelier.operations import mark
    calls = {}

    class Action:
        def trigger(self):
            calls["triggered"] = True

    class FakeView:
        def canvas(self):
            return None

        def setForeGroundColor(self, color):
            calls["color"] = [color.colorModel(), [round(c * 255) for c in color.components()]]

        def setBrushSize(self, size):
            calls["size"] = size

    class Window:
        def activeView(self):
            return FakeView()

    class App:
        def action(self, name):
            calls["action"] = name
            return Action()

        def activeWindow(self):
            return Window()

    return {"result": mark.activate_brush(App(), doc), **calls}


def _error(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - the error is the observed effect
        return f"{type(exc).__name__}: {exc}"
    return None


def panel_checks(out_dir):
    from krita import Selection
    from PyQt5.QtCore import QTimer
    from krita_atelier.comfyui.client import ComfyError
    from krita_atelier.operations import mark
    from krita_atelier.ui.i18n import tr

    res = {}
    doc = new_document("mark-ui", 200, 160)
    kra = os.path.join(out_dir, "mark-ui.kra")
    doc.saveAs(kra)
    doc.waitForDone()
    engine = PanelEngine()
    panel = make_panel(doc, engine)
    res["idle"] = {"bar_hidden": panel.progress_bar.isHidden(), "label": panel.progress_label.text()}

    def bar(p=panel):
        return {"hidden": p.progress_bar.isHidden(), "value": p.progress_bar.value(),
                "maximum": p.progress_bar.maximum(), "label": p.progress_label.text(),
                "label_hidden": p.progress_label.isHidden()}

    # Progress during a job: the engine pauses at step 12 of 30 until the bar was sampled.
    engine.pause_at, samples = 12, {}

    def sample():
        if "12/30" in panel.progress_label.text():
            samples["during"] = bar()
            samples["buttons"] = buttons_enabled(panel)
            engine.resume.set()
        elif not engine.resume.is_set():
            QTimer.singleShot(10, sample)

    QTimer.singleShot(10, sample)
    panel.prompt_edit.setPlainText("a quiet harbour")
    panel.generate_button.click()
    engine.pause_at = None
    res["progress"] = {**samples, "after": bar(), "error": panel.error_label.text()}

    engine.fail_with = ComfyError("boom")
    panel.generate_button.click()
    res["after_error"] = {**bar(), "error": panel.error_label.text()}
    engine.fail_with = None

    engine.block = True
    QTimer.singleShot(200, panel.cancel_button.click)
    panel.generate_button.click()
    engine.block = False
    res["after_cancel"] = {**bar(), "error": panel.error_label.text()}

    # Mark with brush.
    panel.mark_button.click()
    node = mark.find_mark(doc)
    res["mark_button"] = {"top": top_level(doc)[-1], "active": doc.activeNode().name() if doc.activeNode() else None,
                          "result": panel.result_label.text(), "error": panel.error_label.text(),
                          "opacity": node.opacity() if node else None}
    paint_l(node)
    before = snapshot(doc)
    panel.remove_button.click()
    layer = next(n for n in doc.rootNode().childNodes() if n.name() == "Removed object")
    res["remove_with_mark"] = {"mask": mask_values(layer), "error": panel.error_label.text(),
                               "mark_gone": mark.find_mark(doc) is None,
                               "unchanged": all(snapshot(doc).get(k) == v for k, v in before.items() if k != mark.MARK_LAYER)}

    panel.mark_button.click()
    res["ui_mark_fresh"] = mark.mark_selection(doc) is None
    paint_l(mark.find_mark(doc))
    panel.replace_edit.setText("a blue ceramic vase")
    panel.replace_button.click()
    layer = next(n for n in doc.rootNode().childNodes() if n.name() == "Replaced object")
    res["replace_with_mark"] = {"mask": mask_values(layer), "error": panel.error_label.text(),
                                "job": panel.job_label.text(), "mark_gone": mark.find_mark(doc) is None}

    panel.mark_button.click()
    paint_l(mark.find_mark(doc))
    panel.modify_edit.setText("make it golden")
    panel.modify_strength.setValue(0.4)
    panel.modify_button.click()
    layer = next(n for n in doc.rootNode().childNodes() if n.name() == "Modified area")
    res["modify_with_mark"] = {"mask": mask_values(layer), "error": panel.error_label.text(),
                               "mark_gone": mark.find_mark(doc) is None,
                               "strength_range": [panel.modify_strength.minimum(), panel.modify_strength.maximum()]}
    res["recipes"] = {r["operation"]: {"prompt": r["user_prompt"], "strength": r["params"].get("strength"),
                                       "denoise": r["params"]["denoise"]}
                      for r in recipes(kra) if r["operation"] in ("remove", "replace", "modify")}

    panel.replace_edit.setText("")
    panel.mark_button.click()
    panel.replace_button.click()
    res["replace_empty"] = panel.error_label.text()

    # Clear mark; then no mark and no selection: a clear message and no engine call.
    panel.clear_mark_button.click()
    res["clear"] = {"gone": mark.find_mark(doc) is None, "result": panel.result_label.text()}
    panel.clear_mark_button.click()
    res["clear_again"] = panel.result_label.text()
    doc.setSelection(Selection())
    graphs, before = len(engine.graphs), snapshot(doc)
    panel.replace_edit.setText("a vase")
    panel.modify_edit.setText("golden")
    messages = {}
    for key, button in (("remove", panel.remove_button), ("replace", panel.replace_button),
                        ("modify", panel.modify_button)):
        button.click()
        messages[key] = panel.error_label.text()
    res["no_mask"] = {"messages": messages, "graphs": len(engine.graphs) - graphs,
                      "unchanged": snapshot(doc) == before, "bar_hidden": panel.progress_bar.isHidden()}
    res["expected_no_mask"] = {"remove": tr("error_no_selection_remove", "en"),
                               "replace": tr("error_no_mask_replace", "en"),
                               "modify": tr("error_no_mask_modify", "en")}

    es = make_panel(doc, PanelEngine(), language="es")
    res["spanish"] = [es.mark_button.text(), es.clear_mark_button.text(), es.replace_button.text(),
                      es.modify_button.text()]
    res["tree"] = tree(doc.rootNode())
    doc.close()
    return res


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        out_dir = os.environ["ATELIER_OUT_DIR"]
        result = {"ok": True, "ops": operations(out_dir), "panel": panel_checks(out_dir)}
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f, default=str)
