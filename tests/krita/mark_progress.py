"""Headless check (run with scripts/krita-headless.sh): progress reporting and the per-operation
"Atelier mark" layers (remove, replace, modify, add), driven directly and through the docker panel,
with fake engines. Writes the observed effects as JSON to $ATELIER_RESULT."""
import json
import os
import traceback
from types import SimpleNamespace

from operations_fake import FakeEngine, new_document, recipes, snapshot, tree
from ui_panel import (PanelEngine, Recorder, buttons_enabled, make_panel, process_events_until,
                      top_level)

L_SHAPE = ((40, 40, 80, 16), (40, 40, 16, 80))  # bbox 40..119, (100, 100) unpainted
SMALL = (20, 20, 20, 20)  # a second, disjoint painted box for the other operation's mark
INSIDE, BBOX_ONLY = (48, 100), (100, 100)
REMOVE, REPLACE, MODIFY, ADD = "remove", "replace", "modify", "add"


def paint(node, rects=L_SHAPE, color=(230, 30, 30)):
    """Paint boxes on a mark like a brush would."""
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    for x, y, w, h in rects:
        img = QImage(w, h, QImage.Format_ARGB32)
        img.fill(QColor(*color))
        node.setPixelData(nodes.bgra_bytes(img), x, y, w, h)


def mask_values(layer):
    mask = layer.childNodes()[0]
    return {"name": mask.name(), "type": mask.type(),
            "inside": bytes(mask.pixelData(*INSIDE, 1, 1))[0],
            "bbox_only": bytes(mask.pixelData(*BBOX_ONLY, 1, 1))[0]}


def events_of(events):
    return [[e.stage, e.index, e.count, e.value, e.maximum] for e in events]


def _base(name):
    """A layer name without the image tag the panel adds ("Removed object · Background")."""
    from krita_atelier.export_names import untag
    return untag(name)[0]


class MarkWatchEngine(FakeEngine):
    """Records the visibility of every mark layer whenever an image is uploaded."""

    def __init__(self, doc):
        super().__init__()
        self.doc, self.marks_at_upload, self.fail = doc, [], False
        self.fail_object = False  # fail only the generation of a new object (Replace's 2nd step)

    def upload(self, path, name=None):
        from krita_atelier.operations import mark
        self.marks_at_upload.append({node.name(): node.visible() for node in mark.marks(self.doc)})
        return super().upload(path, name)

    def run(self, graph, timeout=600, progress=None):
        if self.fail:
            raise RuntimeError("engine failed")
        if self.fail_object and any(n["class_type"] == "EmptyLatentImage" for n in graph.values()):
            raise RuntimeError("object generation failed")
        return super().run(graph, timeout, progress)


def mark_state(doc, operation):
    from krita_atelier.operations import mark
    node = mark.find_mark(doc, operation)
    return {"exists": node is not None, "visible": node.visible() if node is not None else None,
            "painted": mark.mark_selection(doc, operation) is not None,
            "bbox": mark.mark_bbox(doc, operation)}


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

    # One mark per operation, each on its own layer with its own colour.
    node = mark.ensure_mark(doc, REMOVE)
    res["mark_created"] = {"name": node.name(), "top": top_level(doc)[-1], "opacity": node.opacity(),
                           "visible": node.visible(),
                           "active": doc.activeNode().name() if doc.activeNode() else None,
                           "empty_mask": mark.mask_selection(doc, REMOVE) is None,
                           "colors": {op: mark.mark_color(op) for op in mark.OPERATIONS},
                           "names": {op: mark.mark_name(op) for op in mark.OPERATIONS}}
    paint(node)
    sel = mark.mark_selection(doc, REMOVE)
    res["mark_selection"] = [sel.x(), sel.y(), sel.width(), sel.height()]
    # a softened edge stays soft in the selection (the operations grow and feather it after)
    soft_doc = new_document("mark-soft", 100, 40)
    soft = mark.ensure_mark(soft_doc, MODIFY)
    from PyQt5.QtCore import QByteArray as _QBA
    ramp = bytearray()
    for _y in range(40):
        for x in range(100):
            ramp += bytes((0, 200, 0, 0 if x < 20 else 255 if x >= 60 else (x - 20) * 255 // 40))
    soft.setPixelData(_QBA(bytes(ramp)), 0, 0, 100, 40)
    soft_sel = mark.mark_selection(soft_doc, MODIFY)
    res["mark_graded"] = {"values": [bytes(soft_sel.pixelData(x, 20, 1, 1))[0] for x in (10, 40, 80)],
                          "bbox": list(mark.mark_bbox(soft_doc, MODIFY))}
    soft_doc.close()
    res["remove_bbox"] = mark.mark_bbox(doc, REMOVE)

    # A second operation's mark coexists; neither interferes with the other.
    paint(mark.ensure_mark(doc, REPLACE), [SMALL], (40, 110, 230))
    res["coexist"] = {"layers": [n.name() for n in mark.marks(doc)],
                      "remove": mark_state(doc, REMOVE), "replace": mark_state(doc, REPLACE),
                      "add": mark_state(doc, ADD)}
    mark.ensure_mark(doc, REMOVE)  # re-showing one mark must not delete or move the other
    paint(mark.find_mark(doc, REPLACE), [SMALL], (40, 110, 230))  # repaint after it went under
    res["coexist_after_reshow"] = {"layers": [n.name() for n in mark.marks(doc)],
                                   "remove": mark_state(doc, REMOVE), "replace": mark_state(doc, REPLACE)}

    before, uploads = snapshot(doc), len(engine.marks_at_upload)
    events = []
    result = remove(doc, mark.mark_selection(doc, REMOVE), seed=3, engine=engine, settings=settings,
                    on_progress=events.append)
    res["remove"] = {"layer": result.layer.name(), "mask": mask_values(result.layer),
                     "events": events_of(events),
                     "marks_at_upload": engine.marks_at_upload[uploads:],
                     "remove_after": mark_state(doc, REMOVE), "replace_after": mark_state(doc, REPLACE),
                     "top_level": top_level(doc)}

    # Selection is the fallback when that operation has no mark.
    rect = Selection()
    rect.select(10, 10, 30, 20, 255)
    doc.setSelection(rect)
    fallback = mark.mask_selection(doc, MODIFY)
    res["selection_fallback"] = [fallback.x(), fallback.y(), fallback.width(), fallback.height()]
    doc.setSelection(Selection())

    # Clear only the requested operation's mark.
    paint(mark.ensure_mark(doc, REMOVE))
    res["clear_replace"] = [mark.clear_mark(doc, REPLACE), mark.find_mark(doc, REPLACE) is None,
                            mark.find_mark(doc, REMOVE) is not None]

    # Replace and modify use and discard only their own mark.
    mark.clear_mark(doc, REPLACE)
    paint(mark.ensure_mark(doc, REPLACE))
    graphs = len(engine.graphs)
    result = replace(doc, mark.mask_selection(doc, REPLACE), "a blue ceramic vase", seed=4, engine=engine,
                     settings=settings)
    jobs_run = engine.graphs[graphs:]
    res["replace"] = {"layer": result.layer.name(), "mask": mask_values(result.layer),
                      "jobs": [{"denoise": g["inputs"].get("KSampler", {}).get("denoise"),
                                "masked_fill": "INPAINT_MaskedFill" in g["types"],
                                "object": "EmptyLatentImage" in g["types"],
                                "prompt": g["prompts"][0]} for g in jobs_run],
                      "layers": top_level(doc),
                      "operation": result.recipe.operation,
                      "replace_after": mark_state(doc, REPLACE)}
    paint(mark.ensure_mark(doc, REPLACE))
    layers, engine.fail_object = top_level(doc), True
    res["replace_failed"] = {"error": _error(lambda: replace(doc, mark.mask_selection(doc, REPLACE),
                                                             "a red chair", engine=engine,
                                                             settings=settings)),
                             "layers_unchanged": top_level(doc) == layers,
                             "replace_after": mark_state(doc, REPLACE)}
    engine.fail_object = False
    mark.clear_mark(doc, REPLACE)
    res["replace_empty_prompt"] = _error(lambda: replace(doc, mark.mark_selection(doc, REPLACE), "  ",
                                                          engine=engine, settings=settings))

    paint(mark.ensure_mark(doc, MODIFY), color=(40, 170, 90))
    graphs = len(engine.graphs)
    result = modify(doc, mark.mask_selection(doc, MODIFY), "make it golden", strength=0.4, seed=5,
                    engine=engine, settings=settings)
    graph = engine.graphs[graphs]
    res["modify"] = {"layer": result.layer.name(), "mask": mask_values(result.layer),
                     "denoise": graph["inputs"]["KSampler"]["denoise"],
                     "masked_fill": "INPAINT_MaskedFill" in graph["types"], "prompt": graph["prompts"][0],
                     "modify_after": mark_state(doc, MODIFY)}
    res["modify_bad_strength"] = _error(lambda: modify(doc, mark.mark_selection(doc, MODIFY), "x",
                                                        strength=1.0, engine=engine, settings=settings))

    # An already improved text (LLM or user) is used verbatim, without a second enhancement.
    from krita_atelier.prompting.enhancer import EnhancedPrompt
    paint(mark.ensure_mark(doc, REPLACE))
    graphs = len(engine.graphs)
    result = replace(doc, mark.mark_selection(doc, REPLACE), "ignored", engine=engine,
                     settings=settings, enhanced=EnhancedPrompt("CUSTOM POSITIVE vase",
                                                                "CUSTOM NEGATIVE", "en"))
    res["replace_enhanced"] = {"prompt": next(g["prompts"][0] for g in engine.graphs[graphs:]
                                              if "EmptyLatentImage" in g["types"]),
                               "positive": result.recipe.positive}
    paint(mark.ensure_mark(doc, MODIFY), color=(40, 170, 90))
    graphs = len(engine.graphs)
    result = modify(doc, mark.mark_selection(doc, MODIFY), "ignored", strength=0.3, engine=engine,
                    settings=settings, enhanced=EnhancedPrompt("CUSTOM POSITIVE golden",
                                                               "CUSTOM NEGATIVE", "en"))
    res["modify_enhanced"] = {"prompt": engine.graphs[graphs]["prompts"][0],
                              "positive": result.recipe.positive}

    # A failed job keeps the mark; the other operations' marks are untouched.
    paint(mark.ensure_mark(doc, REMOVE))
    paint(mark.ensure_mark(doc, MODIFY), color=(40, 170, 90))
    layers, engine.fail = top_level(doc), True
    res["failure"] = {"error": _error(lambda: remove(doc, mark.mark_selection(doc, REMOVE), engine=engine,
                                                     settings=settings)),
                      "remove_after": mark_state(doc, REMOVE), "modify_after": mark_state(doc, MODIFY),
                      "layers_unchanged": top_level(doc) == layers}
    engine.fail = False

    # The add mark defines the placement (feet at the bottom centre, height of the paint).
    paint(mark.ensure_mark(doc, ADD), [(60, 90, 40, 50)], (235, 190, 30))
    res["add_mark"] = {"bbox": mark.mark_bbox(doc, ADD),
                       "placement": list(plan_placement(mark.mark_bbox(doc, ADD)))}

    original = [r for r in recipes(kra) if r["operation"] in ("replace", "modify")
                and r["user_prompt"] != "ignored"]  # ignore the explicit enhanced= runs
    res["recipes"] = {r["operation"]: r["params"] for r in original}
    res["recipe_prompts"] = {r["operation"]: r["user_prompt"] for r in original}
    res["brush"] = mark.activate_brush(Krita.instance(), doc, REMOVE)
    action = Krita.instance().action(mark.BRUSH_TOOL)
    res["brush_action_checked"] = action.isChecked() if action is not None else None
    res["brush_fake_view"] = _brush_with_fake_view(doc, MODIFY)
    res["eraser_fake_view"] = {mode: _eraser_with_fake_view(doc, True, mode)
                               for mode in ("add", "erase", "soften", "line", "polygon")}
    res["fill_selection"] = _fill_selection()
    res["helpers_hidden"] = _helpers_hidden()
    from krita import ManagedColor, View
    res["brush_api"] = {"setBrushSize": hasattr(View, "setBrushSize"),
                        "setForeGroundColor": hasattr(View, "setForeGroundColor"),
                        "fromQColor": hasattr(ManagedColor, "fromQColor")}

    # Phase 1 documents: the legacy layer becomes the operation's mark, painted content kept.
    mark.clear_mark(doc, ADD)
    legacy = doc.createNode(mark.MARK_LAYER, "paintlayer")
    doc.rootNode().addChildNode(legacy, None)
    paint(legacy)
    renamed = mark.ensure_mark(doc, ADD)
    res["legacy"] = {"name": renamed.name(), "painted": mark.mark_selection(doc, ADD) is not None,
                     "layers": [n.name() for n in mark.marks(doc)]}
    res["clear"] = [mark.clear_mark(doc, op) for op in mark.OPERATIONS]
    res["clear_again"] = [mark.clear_mark(doc, op) for op in mark.OPERATIONS]
    res["marks_left"] = [n.name() for n in mark.marks(doc)]
    doc.close()
    return res


def plan_placement(box):
    from krita_atelier.operations import plan
    return plan.placement_from_bbox(*box)


def _eraser_with_fake_view(doc, checked, mode):
    """activate_colour in `mode` when Krita's eraser mode starts `checked`: the plain brush
    turns it off, then Erase turns it on; Soften takes the blur preset. Returns the eraser mode
    at the end, the presets the view got and the result."""
    from krita_atelier.operations import mark
    state = {"checked": checked, "presets": [], "tools": [], "calls": []}

    class Action:
        def __init__(self, name):
            self.name = name

        def trigger(self):
            if self.name == mark.ERASE_MODE:
                state["checked"] = not state["checked"]
            else:
                state["tools"].append(self.name)
            state["calls"].append("trigger:" + self.name)

        def isChecked(self):
            return state["checked"] if self.name == mark.ERASE_MODE else False

    class FakeView:
        def canvas(self):
            return None

        def setCurrentBrushPreset(self, preset):
            state["presets"].append(preset)
            state["calls"].append("preset")

        def __getattr__(self, name):
            return lambda *args: state["calls"].append(name)

    class Window:
        def activeView(self):
            return FakeView()

    class App:
        def action(self, name):
            return Action(name)

        def resources(self, kind):
            return {"b) Basic-1": "BASIC", "x) Filter Blur": "BLUR"} if kind == "preset" else {}

        def activeWindow(self):
            return Window()

    result = mark.activate_colour(App(), doc, (255, 255, 255), mode=mode)
    return {"eraser_mode": state["checked"], "presets": state["presets"], "result": result,
            "tools": state["tools"], "calls": state["calls"]}


def _fill_selection():
    """A polygon drawn with the polygonal selection tool becomes part of a mask: the selection is
    painted on the mask layer in its colour, what was there is kept, and the selection goes."""
    from krita import Krita, Selection
    from krita_atelier.operations import mark
    from krita_atelier.workbench import nodes
    from PyQt5.QtGui import QColor, QImage
    doc = Krita.instance().createDocument(40, 30, "fill-selection", "RGBA", "U8", "", 72.0)
    try:
        image = QImage(40, 30, QImage.Format_ARGB32)
        image.fill(QColor(0, 0, 0, 0))
        image.setPixelColor(35, 25, QColor(255, 0, 0, 255))  # painted before: kept
        layer = nodes.add_paint_layer(doc, doc.rootNode(), "Mask", image)
        empty = mark.fill_selection(doc, layer, (255, 0, 0))  # no selection: nothing done
        sel = Selection()
        sel.select(5, 5, 10, 8, 255)
        doc.setSelection(sel)
        painted = mark.fill_selection(doc, layer, (255, 0, 0))
        cut = Selection()
        cut.select(5, 5, 3, 8, 255)  # the left part of the polygon taken away again
        doc.setSelection(cut)
        erased = mark.erase_selection(doc, layer)
        def at(x, y):
            return list(bytes(layer.pixelData(x, y, 1, 1)))  # BGRA
        # no selection at all afterwards: an empty live one confines every brush stroke (nothing
        # paints) and is taken as the job's area
        return {"empty": empty, "painted": painted, "inside": at(8, 8), "outside": at(20, 20),
                "kept": at(35, 25), "selection_after": doc.selection() is not None,
                "erased": erased, "taken_away": at(6, 8)[3]}
    finally:
        doc.close()


def _brush_with_fake_view(doc, operation):
    """activate_brush against a stand-in window/view (headless Krita has none): the tool action
    is triggered, and the view gets this operation's colour and the brush size."""
    from krita_atelier.operations import mark
    calls = {}

    class Action:
        def trigger(self):
            calls["triggered"] = True

        def isChecked(self):
            return False

    class FakeView:
        def canvas(self):
            return None

        def setForeGroundColor(self, color):
            calls["color"] = [color.colorModel(), [round(c * 255) for c in color.components()]]

        def setBrushSize(self, size):
            calls["size"] = size

        def setCurrentBrushPreset(self, preset):
            calls["preset"] = preset

        def setCurrentBlendingMode(self, mode):
            calls["blend"] = mode

        def setPaintingOpacity(self, opacity):
            calls["opacity"] = opacity

    class Window:
        def activeView(self):
            return FakeView()

    class App:
        def action(self, name):
            calls.setdefault("action", name)  # the tool; the eraser toggle is read afterwards
            return Action()

        def resources(self, kind):
            return {"b) Basic-1": "BASIC-1"} if kind == "preset" else {}

        def activeWindow(self):
            return Window()

    return {"result": mark.activate_brush(App(), doc, operation), **calls}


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
    from krita_atelier.ui.panel import default_operations

    res = {}
    doc = new_document("mark-ui", 200, 160)
    kra = os.path.join(out_dir, "mark-ui.kra")
    doc.saveAs(kra)
    doc.waitForDone()
    engine = PanelEngine()
    real = default_operations()
    ops = SimpleNamespace(**{key: Recorder(value) if callable(value) else value
                             for key, value in vars(real).items()})
    panel = make_panel(doc, engine, ops=ops)
    res["idle"] = {"bar_hidden": panel.progress_bar.isHidden(), "label": panel.progress_label.text()}
    sections = [op for op in mark.OPERATIONS if op != "who"]  # who: one button per look tab
    res["mark_buttons"] = {"remove": [panel.mark_buttons[op].text() for op in sections],
                           "clear": [panel.clear_mark_buttons[op].text() for op in sections],
                           "aliases": [panel.mark_button is panel.mark_buttons["remove"],
                                       panel.clear_mark_button is panel.clear_mark_buttons["remove"]]}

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

    # The Objects marks on the shared mask panel: Add (the brush), Erase, Soften edge, Refine edge
    mp = panel.mark_panels
    res["mark_panels"] = {"ops": sorted(mp), "add": [mp[op].add_buttons[op].text() for op in sorted(mp)],
                          "same_button": all(panel.mark_buttons[op] is mp[op].add_buttons[op]
                                             for op in mp)}
    mark.ensure_mark(doc, MODIFY)
    paint(mark.find_mark(doc, MODIFY), [SMALL], (40, 200, 80))
    mp[MODIFY].erase_buttons[MODIFY].click()
    res["mark_erase"] = {"args": ops.activate_mark_tool.calls[-1]["args"],
                         "result": panel.result_label.text(), "error": panel.error_label.text()}
    modify_mark = mark.find_mark(doc, MODIFY)
    before_alpha = bytes(modify_mark.pixelData(0, 0, doc.width(), doc.height()))[3::4]
    mp[MODIFY].refine_sliders["shift"][0].setValue(80)
    process_events_until(lambda: False, 500)
    after_alpha = bytes(modify_mark.pixelData(0, 0, doc.width(), doc.height()))[3::4]
    res["mark_refine"] = {"grew": sum(1 for v in after_alpha if v) > sum(1 for v in before_alpha if v),
                          "result": panel.result_label.text(), "error": panel.error_label.text()}
    mp[MODIFY].keep_refined()
    mark.clear_mark(doc, MODIFY)

    # Each section has its own mark; the remove one is still the old alias.
    panel.mark_buttons[REMOVE].click()
    res["mark_button"] = {"top": top_level(doc)[-1],
                          "active": doc.activeNode().name() if doc.activeNode() else None,
                          "result": panel.result_label.text(), "error": panel.error_label.text(),
                          "names": [n.name() for n in mark.marks(doc)]}
    paint(mark.find_mark(doc, REMOVE))
    panel.mark_buttons[REPLACE].click()
    paint(mark.find_mark(doc, REPLACE), [SMALL], (40, 110, 230))
    res["two_marks"] = {"layers": [n.name() for n in mark.marks(doc)],
                        "remove_bbox": mark.mark_bbox(doc, REMOVE),
                        "replace_bbox": mark.mark_bbox(doc, REPLACE)}
    before = snapshot(doc)
    panel.remove_button.click()
    layer = next(n for n in doc.rootNode().childNodes() if _base(n.name()) == "Removed object")
    res["remove_with_mark"] = {"mask": mask_values(layer), "error": panel.error_label.text(),
                               "remove_after": mark_state(doc, REMOVE),
                               "replace_after": mark_state(doc, REPLACE)}

    panel.mark_buttons[REPLACE].click()
    res["ui_mark_kept"] = mark.mark_bbox(doc, REPLACE)  # the other mark's paint survives the remove
    mark.clear_mark(doc, REPLACE)
    paint(mark.ensure_mark(doc, REPLACE))
    panel.replace_edit.setText("a blue ceramic vase")
    panel.replace_button.click()
    layer = next(n for n in doc.rootNode().childNodes() if _base(n.name()) == "Replaced object")
    res["replace_with_mark"] = {"mask": mask_values(layer), "error": panel.error_label.text(),
                                "job": panel.job_label.text(),
                                "replace_after": mark_state(doc, REPLACE)}

    panel.mark_buttons[MODIFY].click()
    paint(mark.find_mark(doc, MODIFY), color=(40, 170, 90))
    panel.modify_edit.setText("make it golden")
    panel.modify_strength.setValue(0.4)
    panel.modify_button.click()
    layer = next(n for n in doc.rootNode().childNodes() if _base(n.name()) == "Modified area")
    res["modify_with_mark"] = {"mask": mask_values(layer), "error": panel.error_label.text(),
                               "modify_after": mark_state(doc, MODIFY),
                               "strength_range": [panel.modify_strength.minimum(),
                                                  panel.modify_strength.maximum()]}

    # Add object: the yellow mark sets feet_x, feet_y and height; no selection needed.
    panel.mark_buttons[ADD].click()
    res["add_mark_message"] = panel.result_label.text()
    paint(mark.find_mark(doc, ADD), [(60, 90, 40, 50)], (235, 190, 30))
    doc.setSelection(Selection())
    panel.object_edit.setText("a small ferret")
    panel.light_combo.setCurrentIndex(panel.light_combo.findData("right"))
    panel.add_scale_check.setChecked(False)  # as tall as the mark
    panel.add_object_button.click()
    call = ops.add_object.calls[-1]
    res["add_with_mark"] = {"error": panel.error_label.text(),
                            "call": {k: call[k] for k in ("feet_x", "feet_y", "height", "light_from")},
                            "add_after": mark_state(doc, ADD)}
    res["recipes"] = {r["operation"]: {"prompt": r["user_prompt"],
                                       "strength": r["params"].get("strength"),
                                       "denoise": r["params"].get("denoise",
                                                                  r["params"].get("removal", {}).get("denoise")),
                                       "refine": r["params"].get("refine_denoise")}
                      for r in recipes(kra) if r["operation"] in ("remove", "replace", "modify")}

    panel.replace_edit.setText("")
    panel.mark_buttons[REPLACE].click()
    panel.replace_button.click()
    res["replace_empty"] = panel.error_label.text()

    # Clear mark: only that operation's mark; then no mark and no selection: a clear message.
    paint(mark.ensure_mark(doc, REMOVE))
    paint(mark.ensure_mark(doc, MODIFY), color=(40, 170, 90))
    panel.clear_mark_buttons[REMOVE].click()
    res["clear"] = {"remove_gone": mark.find_mark(doc, REMOVE) is None,
                    "modify_kept": mark.find_mark(doc, MODIFY) is not None,
                    "result": panel.result_label.text()}
    panel.clear_mark_buttons[REMOVE].click()
    res["clear_again"] = panel.result_label.text()
    mark.clear_mark(doc, MODIFY)  # no marks left for the missing-mask messages
    doc.setSelection(Selection())
    graphs, before = len(engine.graphs), snapshot(doc)
    panel.replace_edit.setText("a vase")
    panel.modify_edit.setText("golden")
    messages = {}
    for key, button in ((REMOVE, panel.remove_button), (REPLACE, panel.replace_button),
                        (MODIFY, panel.modify_button)):
        button.click()
        messages[key] = panel.error_label.text()
    res["no_mask"] = {"messages": messages, "graphs": len(engine.graphs) - graphs,
                      "unchanged": snapshot(doc) == before, "bar_hidden": panel.progress_bar.isHidden()}
    res["expected_no_mask"] = {"remove": tr("error_no_selection_remove", "en"),
                               "replace": tr("error_no_mask_replace", "en"),
                               "modify": tr("error_no_mask_modify", "en")}

    es = make_panel(doc, PanelEngine(), language="es")
    res["spanish"] = [es.mark_buttons[REMOVE].text(), es.clear_mark_buttons[REMOVE].text(),
                      es.replace_button.text(), es.modify_button.text()]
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


def _helpers_hidden():
    """Every way a job reads the photo leaves out every plugin helper: the marks, SAM's points,
    the Detect preview and a Portrait or Landscape masks group (the points used to reach the
    engine); each helper is shown again afterwards, the job's own mark excepted on success."""
    from krita import Krita
    from krita_atelier.operations import export, mark, mask_points, sources, technique_mix
    from krita_atelier.vision import detect
    from krita_atelier.workbench import nodes
    from PyQt5.QtGui import QColor, QImage
    doc = Krita.instance().createDocument(20, 10, "helpers", "RGBA", "U8", "", 72.0)
    try:
        for node in doc.rootNode().childNodes():
            node.remove()

        def solid(colour):
            image = QImage(20, 10, QImage.Format_ARGB32)
            image.fill(QColor(*colour))
            return image

        nodes.add_paint_layer(doc, doc.rootNode(), "Photo", solid((200, 30, 30)))
        group = nodes.add_group(doc, doc.rootNode(), "Atelier face 1 masks")
        nodes.add_paint_layer(doc, group, "Mask: skin", solid((0, 0, 255)))
        nodes.add_paint_layer(doc, doc.rootNode(), "Atelier preview", solid((230, 0, 230)))
        nodes.add_paint_layer(doc, doc.rootNode(), "Atelier points", solid((0, 255, 0)))
        mark.ensure_mark(doc, "remove")
        mark.find_mark(doc, "remove").setPixelData(
            bytes(nodes.bgra_bytes(solid((255, 255, 0)))), 0, 0, 20, 10)
        doc.refreshProjection()

        def colour(image):
            return list(QColor(image.pixel(5, 5)).getRgb()[:3])

        reads = {"photo_projection": colour(sources.photo_projection(doc)),
                 "visible_canvas": colour(technique_mix._visible_canvas(doc)),
                 "detect_canvas": colour(detect._canvas(doc)),
                 "points_canvas": colour(mask_points._canvas(doc)),
                 "export_final": colour(export._final_image(doc, 20, 10))}
        with mark.hidden_marks(doc, "remove"):
            doc.refreshProjection()
            doc.waitForDone()
            reads["during_job"] = list(doc.projection(5, 5, 1, 1).pixelColor(0, 0).getRgb()[:3])
        shown = {n.name(): n.visible() for n in doc.rootNode().childNodes()}
        return {"reads": reads, "shown_after": shown}
    finally:
        doc.close()
