"""Headless check (run with scripts/krita-headless.sh): technique mixing with weights and region
masks, on a document with user layers, using a fake engine."""
import json
import os
import traceback

from operations_fake import FakeEngine, new_document, recipes, snapshot
from ui_panel import top_level


def half_mask(width, height, left=True):
    from PyQt5.QtGui import QColor, QImage
    image = QImage(width, height, QImage.Format_Grayscale8)
    image.fill(QColor(0, 0, 0))
    start, end = (0, width // 2) if left else (width // 2, width)
    for y in range(height):
        for x in range(start, end):
            image.setPixelColor(x, y, QColor(255, 255, 255))
    return image


def mask_values(layer):
    mask = layer.childNodes()[0]
    return {"name": mask.name(), "type": mask.type(),
            "left": bytes(mask.pixelData(15, 15, 1, 1))[0],
            "right": bytes(mask.pixelData(100, 15, 1, 1))[0]}


def stage_events(events):
    return [[e.stage, e.index, e.count] for e in events if e.value is None]


def build(out_dir):
    from krita_atelier.operations.technique_mix import Choice, clear_mix, mix

    res = {"ok": True}
    doc = new_document("mix-it", 200, 160)
    kra = os.path.join(out_dir, "mix.kra")
    doc.saveAs(kra)
    doc.waitForDone()
    engine = FakeEngine()
    before = snapshot(doc)
    masks = {"subject": half_mask(200, 160, left=True),
             "background": half_mask(200, 160, left=False)}
    events = []
    result = mix(doc, "a woman in a red dress", [
        Choice("oil_impasto", 0.7, region="background"),
        Choice("watercolor", 0.3, region="subject"),
    ], masks=masks, seed=5, engine=engine, on_progress=events.append)
    res["mix"] = {
        "layers": [[layer.name(), layer.opacity(), mask_values(layer) if layer.childNodes() else None]
                   for layer in result.layers],
        "top_level": top_level(doc),
        "graphs": len(engine.graphs),
        "prompts": [graph["prompts"] for graph in engine.graphs],
        "events": stage_events(events),
        "recipe": {"operation": result.recipe.operation,
                   "techniques": result.recipe.params["techniques"],
                   "path": str(result.recipe_path) if result.recipe_path else None},
        "unchanged": all(snapshot(doc).get(k) == v for k, v in before.items()),
    }
    res["recipes"] = [{"operation": r["operation"], "count": len(r["params"]["techniques"])}
                      for r in recipes(kra) if r["operation"] == "technique_mix"]
    res["clear"] = [clear_mix(doc), clear_mix(doc)]
    res["after_clear"] = top_level(doc)

    canvas_engine = FakeEngine()
    mark = doc.createNode("Atelier mark: remove", "paintlayer")  # a visible mark never reaches it
    doc.rootNode().addChildNode(mark, None)
    before = snapshot(doc)
    cache = os.path.join(out_dir, "style-cache")
    canvas = mix(doc, "", [Choice("oil_impasto", 0.7), Choice("watercolor", 0.3)],
                 seed=8, engine=canvas_engine, source="canvas", strength=0.4, cache_dir=cache)
    repaints = [g for g in canvas_engine.graphs if "VAEEncode" in g["types"]]
    examples = [g for g in canvas_engine.graphs if "EmptyLatentImage" in g["types"]]
    res["canvas"] = {
        "layers": [[layer.name(), layer.opacity()] for layer in canvas.layers],
        "uploads": [u["size"] for u in canvas_engine.uploads],
        "types": [graph["types"] for graph in repaints],
        "denoise": [graph["inputs"]["KSampler"]["denoise"] for graph in repaints],
        "prompts": [graph["prompts"][0] for graph in repaints],
        "negatives": [graph["prompts"][1] for graph in repaints],
        "style": [graph["inputs"].get("IPAdapterAdvanced", {}).get("weight_type") for graph in repaints],
        "examples": [graph["prompts"][0] for graph in examples],
        "recipe_styles": [bool(t.get("style_reference")) for t in canvas.recipe.params["techniques"]],
        "params": {k: canvas.recipe.params[k] for k in ("source", "strength")},
        "mark_visible": mark.visible(),
        "unchanged": all(snapshot(doc).get(k) == v for k, v in before.items()),
    }
    mark.remove()
    clear_mix(doc)

    kept_engine = FakeEngine()
    kept = mix(doc, "a cat on a sofa", [Choice("vincent_van_gogh")], seed=8, engine=kept_engine,
               source="canvas", strength=0.85, fidelity=0.7, style_reference=0.6, cache_dir=cache)
    repaint = next(g for g in kept_engine.graphs if "VAEEncode" in g["types"])
    res["canvas_kept"] = {
        "types": repaint["types"],
        "control": repaint["inputs"].get("ControlNetApplyAdvanced", {}).get("strength"),
        "canny": [repaint["inputs"]["Canny"][k] for k in ("low_threshold", "high_threshold")],
        "denoise": repaint["inputs"]["KSampler"]["denoise"],
        "prompt": repaint["prompts"][0],
        "negative": repaint["prompts"][1],
        "style": [repaint["inputs"]["IPAdapterAdvanced"][k] for k in ("weight_type", "weight")],
        "examples": sum("EmptyLatentImage" in g["types"] for g in kept_engine.graphs),
        "style_param": kept.recipe.params.get("style_reference"),
        "fidelity": kept.recipe.params.get("fidelity"),
        "plain_fidelity": canvas.recipe.params.get("fidelity", "missing"),
    }
    clear_mix(doc)
    again = FakeEngine()  # the style example is cached: a second run renders no example
    mix(doc, "a cat on a sofa", [Choice("vincent_van_gogh")], seed=8, engine=again, source="canvas",
        style_reference=0.6, cache_dir=cache)
    res["canvas_cached_examples"] = sum("EmptyLatentImage" in g["types"] for g in again.graphs)
    clear_mix(doc)
    res["canvas_bad_fidelity"] = _error(lambda: mix(doc, "", [Choice("oil_impasto")],
                                                    engine=FakeEngine(), source="canvas",
                                                    fidelity=2.0, cache_dir=cache))
    res["canvas_bad_style"] = _error(lambda: mix(doc, "", [Choice("oil_impasto")],
                                                 engine=FakeEngine(), source="canvas",
                                                 style_reference=1.5, cache_dir=cache))

    blank = new_document("blank-it", 64, 48)
    for node in blank.rootNode().childNodes():
        node.remove()
    blank_engine = FakeEngine()
    res["canvas_blank"] = _error(lambda: mix(blank, "", [Choice("oil_impasto")],
                                             engine=blank_engine, source="canvas"))
    res["canvas_blank_graphs"] = len(blank_engine.graphs)
    res["canvas_bad_strength"] = _error(lambda: mix(doc, "", [Choice("oil_impasto")],
                                                    engine=blank_engine, source="canvas",
                                                    strength=1.5))
    blank.close()

    empty = FakeEngine()
    res["errors"] = {
        "no_prompt": _error(lambda: mix(doc, "  ", [Choice("oil_impasto")], engine=empty)),
        "no_choices": _error(lambda: mix(doc, "a cat", [], engine=empty)),
        "unknown_technique": _error(lambda: mix(doc, "a cat", [Choice("not_a_technique")],
                                                engine=empty)),
        "unknown_region": _error(lambda: mix(doc, "a cat", [Choice("oil_impasto", region="sky")],
                                             engine=empty)),
        "bad_mask": _error(lambda: mix(doc, "a cat", [Choice("oil_impasto", region="subject")],
                                       masks={"subject": half_mask(20, 20)}, engine=empty)),
    }
    res["errors_graphs"] = len(empty.graphs)
    doc.close()
    return res


def _error(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - the error is the observed effect
        return f"{type(exc).__name__}: {exc}"
    return None


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f, default=str)
