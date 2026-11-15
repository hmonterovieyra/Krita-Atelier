"""Headless check (run with scripts/krita-headless.sh): the face, hand and foot enhancer finds
each part with SAM 3.1 (faked per concept) and repaints it on its own layer at the chosen
strength; tiny detections are skipped and the user's marks are left as they were."""
import json
import os
import traceback

from detect import ConceptEngine
from operations_fake import FakeEngine, new_document, snapshot
from segment import mask_image


class DetailEngine(FakeEngine):
    """Detection through `run_nodes` (per-concept masks), repaints through `run`."""

    def __init__(self, masks):
        super().__init__()
        self.concepts = ConceptEngine(masks)

    def run_nodes(self, graph, timeout=600):
        result = self.concepts.run_nodes(graph, timeout)
        self._results.update(self.concepts._results)
        return result


def build(out_dir):
    from krita_atelier.operations import details, mark
    from krita_atelier.operations.jobs import OperationSettings

    settings = OperationSettings(steps=3)
    doc = new_document("details-it", 120, 80)
    own = mark.ensure_mark(doc, "remove")  # a mark the user is painting must survive
    before = snapshot(doc)
    engine = DetailEngine({
        "face": [mask_image(120, 80, [(20, 8, 30, 30)]), mask_image(120, 80, [(100, 5, 8, 8)])],
        "hand": [mask_image(120, 80, [(12, 50, 25, 25)])],
    })
    events = []
    result = details.enhance_details(doc, ["hand", "face", "foot"], strength=0.45, seed=3,
                                     engine=engine, settings=settings,
                                     on_progress=lambda e: events.append(e.stage))
    repaints = [g for g in engine.graphs if "KSampler" in g["types"]]
    res = {"ok": True,
           "layers": [layer.name() for layer in result.layers],
           "counts": result.counts,
           "detection_runs": engine.concepts.runs,
           "denoise": [g["inputs"]["KSampler"]["denoise"] for g in repaints],
           "prompts": [g["prompts"][0] for g in repaints],
           "sharpened": ["ImageUpscaleWithModel" in g["types"] for g in repaints],
           "work_scale": [g["inputs"]["ImageScale"]["width"] for g in repaints],
           "top": [n.name() for n in doc.rootNode().childNodes()][-3:],
           "unchanged": all(snapshot(doc).get(k) == v for k, v in before.items()),
           "mark_kept": mark.find_mark(doc, "remove") is not None,
           "mark_visible": own.visible(),
           "recipe": {k: result.recipe.params[k] for k in ("kinds", "strength")},
           "items": [[d["kind"], d["bbox"]] for d in result.recipe.params["details"]],
           "stages": sorted(set(events))}
    # Marked mode: two separate strokes on the details mark become two repaints of the chosen kind.
    marked_doc = new_document("details-marked", 120, 80)
    other = mark.ensure_mark(marked_doc, "modify")  # another operation's mark must survive
    mark.mark_from_masks(marked_doc, "details", [mask_image(120, 80, [(10, 10, 30, 30)]),
                                                 mask_image(120, 80, [(80, 40, 30, 30)])])
    marked_engine = DetailEngine({})
    marked = details.enhance_marked(marked_doc, mark.mask_selection(marked_doc, "details"), "hand",
                                    strength=0.4, seed=3, engine=marked_engine, settings=settings)
    marked_repaints = [g for g in marked_engine.graphs if "KSampler" in g["types"]]
    res["marked"] = {"layers": [layer.name() for layer in marked.layers], "counts": marked.counts,
                     "prompts": [g["prompts"][0] for g in marked_repaints],
                     "detected": marked_engine.concepts.runs,
                     "regions": [d["bbox"] for d in marked.recipe.params["details"]],
                     "mode": marked.recipe.params["mode"],
                     "mark_gone": mark.find_mark(marked_doc, "details") is None,
                     "other_kept": mark.find_mark(marked_doc, "modify") is not None}
    marked_doc.close()
    none = details.enhance_details(doc, ["foot"], engine=DetailEngine({}), settings=settings)
    res["none"] = [none.layers, none.counts]
    try:
        details.enhance_details(doc, ["face"], strength=0.9, engine=DetailEngine({}), settings=settings)
        res["bad_strength"] = "no error"
    except ValueError as exc:
        res["bad_strength"] = str(exc)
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
