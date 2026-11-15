"""Change face: every face in the canvas, or only the selected ones, takes the face of a
reference image (ReActor's inswapper, restored with CodeFormer) on a new "Swapped face" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from pathlib import Path

from ..comfyui import workflows as wf
from ..workbench import nodes
from . import _krita, jobs, mark, masked, plan, preview, progress

LAYER_NAME = "Swapped face"
MASK_NAME = "Swapped face area"
STAGES = ("upload", "generate", "layers")


def swap_faces(doc, reference, selection=None, restore=True, engine=None, settings=None,
               on_progress=None):
    """Swap the faces of what the canvas shows (marks and the Detect preview hidden) for the
    first face of the `reference` image file. With a `selection` only the faces inside it change
    (a transparency mask from the grown, feathered selection). The user's layers stay untouched."""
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
    recipe = jobs.build_recipe("face_swap", "", None, settings, 0, params, model=wf.FACE_SWAP_MODEL)
    return _krita.finish(doc, layer, recipe, [])
