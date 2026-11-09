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
