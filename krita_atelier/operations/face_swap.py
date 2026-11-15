"""Change face: every face in the canvas, or only the selected ones, takes the face of a
reference image (ReActor's inswapper, restored with CodeFormer) on a new "Swapped face" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from pathlib import Path

from ..comfyui import workflows as wf
from ..prompting.enhancer import EnhancedPrompt
from ..vision import detect
from ..workbench import nodes
from . import _krita, jobs, mark, masked, plan, preview, progress

LAYER_NAME = "Swapped face"
MASK_NAME = "Swapped face area"
STAGES = ("upload", "generate", "layers")
# real engine, large painted faces: the swapped face is smooth; a light repaint brings back
# texture and brushwork while keeping the new face
DETAIL_STRENGTH = 0.35


def swap_faces(doc, reference, selection=None, restore=True, detail=DETAIL_STRENGTH, engine=None,
               settings=None, on_progress=None, seed=None):
    """Swap the faces of what the canvas shows (marks and the Detect preview hidden) for the
    first face of the `reference` image file. With a `selection` only the faces inside it change
    (a transparency mask from the grown, feathered selection). With `detail` (0.2..0.7, None: off)
    each new face found again by SAM 3 inside the changed area is repainted at full resolution
    like Enhance details, on its own "Enhanced face" layer. The user's layers stay untouched."""
    path = Path(reference) if reference else None
    if path is None or not path.is_file():
        raise ValueError("change face needs a reference image with a face")
    if selection is not None:
        masked.check_selection(selection, "change face needs a selection around the faces")
    engine, settings = _krita.defaults(engine, settings)
    stages = progress.Stages(on_progress, STAGES)
    width, height = doc.width(), doc.height()

    stages.start("upload")
    with mark.hidden_marks(doc, None), preview.hidden(doc), _krita.scratch() as folder:
        canvas = _krita.upload(engine, _krita.projection(doc), folder, "face_swap", "image")
    source = engine.upload(str(path), _krita.unique_name("face_swap", "reference", path))
    image = _krita.run_image(engine, wf.face_swap(canvas, source, restore=restore), settings,
                             width, height, progress=stages.start("generate"))

    stages.start("layers")
    layer = _krita.add_top_layer(doc, LAYER_NAME, image)
    params = {"reference": str(path), "restore": restore, "selection": None}
    if selection is not None:
        bbox = (selection.x(), selection.y(), selection.width(), selection.height())
        grow, feather = plan.mask_softening(bbox)
        nodes.add_transparency_mask(doc, layer, MASK_NAME,
                                    _krita.softened_mask(selection, (0, 0, width, height),
                                                         grow, feather))
        params["selection"] = list(bbox)
    if detail is not None:
        params["detail"] = {"strength": plan.check_detail_strength(detail),
                            "faces": _detail(doc, selection, detail, seed, engine, settings)}
    recipe = jobs.build_recipe("face_swap", "", None, settings, 0, params, model=wf.FACE_SWAP_MODEL)
    return _krita.finish(doc, layer, recipe, [])


def _inside(box, selection):
    """True when the face box touches the selection (every face counts without one)."""
    if selection is None:
        return True
    x, y, w, h = box
    sx, sy, sw, sh = selection.x(), selection.y(), selection.width(), selection.height()
    return x < sx + sw and sx < x + w and y < sy + sh and sy < y + h


def _detail(doc, selection, strength, seed, engine, settings):
    """Repaint each swapped face lightly at full resolution; returns how many."""
    spec = plan.DETAIL_KINDS["face"]
    prompt = EnhancedPrompt(positive=spec.positive, negative=spec.negative, language="en")
    seed = jobs.resolve_seed(seed)
    found = detect.detect(doc, [(spec.concept, [])], engine=engine, settings=settings)
    faces = [item for item in found.items if item.name == spec.concept
             and plan.worth_detailing(item.bbox) and _inside(item.bbox, selection)]
    for item in faces[:plan.MAX_DETAILS]:
        masked.inpaint_selection(doc, detect.selection_from_masks([found.masks[item.key]]), prompt,
                                 seed, strength, engine, settings, "face_swap", "Enhanced face",
                                 "Enhanced face area", mark_operation=None, sharpen=True)
    return min(len(faces), plan.MAX_DETAILS)
