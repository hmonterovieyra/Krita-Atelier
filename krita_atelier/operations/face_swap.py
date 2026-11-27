"""Change face: every face in the canvas, or only the selected ones, takes the face of a
reference image (ReActor's inswapper, restored with CodeFormer) on a new "Swapped face" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from pathlib import Path

from PyQt5.QtGui import QImage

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
TONE_LAYER = "Original tone"  # the original face in Color mode: its hue and saturation
TEXTURE_LAYER = "Original texture"  # the original face high-passed in Overlay mode: its grain


def swap_faces(doc, reference, selection=None, restore=True, detail=DETAIL_STRENGTH, tone=True,
               texture=True, engine=None, settings=None, on_progress=None, seed=None,
               swapper=None):
    """Swap the faces of what the canvas shows (marks and the Detect preview hidden) for the
    first face of the `reference` image file. With a `selection` only the faces inside it change
    (a transparency mask from the grown, feathered selection). With `detail` (0.2..0.7, None: off)
    each new face found again by SAM 3 inside the changed area is repainted at full resolution
    like Enhance details, on its own "Enhanced face" layer. With `tone` and `texture` the new
    faces take the hue and saturation, and the fine grain, of the faces they replace (editable
    "Original tone" and "Original texture" layers limited to those faces). The user's layers
    stay untouched. `swapper` is ReActor's swap model the user chose; without it HyperSwap when
    ReActor lists it, inswapper otherwise."""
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
        original = _krita.projection(doc)
        canvas = _krita.upload(engine, original, folder, "face_swap", "image")
    source = engine.upload(str(path), _krita.unique_name("face_swap", "reference", path))
    if swapper is None:
        listing = getattr(engine, "face_swappers", None)
        swapper = wf.HYPERSWAP if listing is not None and wf.HYPERSWAP in listing() else None
    image = _krita.run_image(engine, wf.face_swap(canvas, source, restore=restore,
                                                  model=swapper), settings,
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
    faces = _faces(doc, selection, engine, settings) if detail is not None or tone or texture else None
    if detail is not None:
        params["detail"] = {"strength": plan.check_detail_strength(detail),
                            "faces": _detail(doc, faces, detail, seed, engine, settings)}
    if faces and (tone or texture):
        _original_look(doc, original, faces, tone, texture)
    params.update(tone=bool(tone), texture=bool(texture))
    recipe = jobs.build_recipe("face_swap", "", None, settings, 0, params,
                               model=swapper or wf.FACE_SWAP_MODEL)
    return _krita.finish(doc, layer, recipe, [], settings)


def _inside(box, selection):
    """True when the centre of the face is selected (every face counts without a selection):
    with faces 1 and 3 chosen, face 2 between them is left alone."""
    if selection is None:
        return True
    x, y, w, h = box
    return bytes(selection.pixelData(x + w // 2, y + h // 2, 1, 1))[0] > 0


def _faces(doc, selection, engine, settings):
    """The (box, mask) of each changed face, found again by SAM 3 (the largest MAX_DETAILS)."""
    concept = plan.DETAIL_KINDS["face"].concept
    found = detect.detect(doc, [(concept, [])], engine=engine, settings=settings)
    faces = [(item.bbox, found.masks[item.key]) for item in found.items
             if item.name == concept and plan.worth_detailing(item.bbox)
             and _inside(item.bbox, selection)]
    return faces[:plan.MAX_DETAILS]


def _detail(doc, faces, strength, seed, engine, settings):
    """Repaint each swapped face lightly at full resolution; returns how many."""
    spec = plan.DETAIL_KINDS["face"]
    prompt = EnhancedPrompt(positive=spec.positive, negative=spec.negative, language="en")
    seed = jobs.resolve_seed(seed)
    for _, face_mask in faces:
        masked.inpaint_selection(doc, detect.selection_from_masks([face_mask]), prompt,
                                 seed, strength, engine, settings, "face_swap", "Enhanced face",
                                 "Enhanced face area", mark_operation=None, sharpen=True)
    return len(faces)


def _faces_mask(faces, width, height):
    """The changed faces as one soft-edged grayscale mask (white on the faces)."""
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QColor, QPainter
    union = QImage(width, height, QImage.Format_RGB32)
    union.fill(QColor(0, 0, 0))
    painter = QPainter(union)
    painter.setCompositionMode(QPainter.CompositionMode_Lighten)
    for _, face_mask in faces:
        painter.drawImage(0, 0, face_mask.convertToFormat(QImage.Format_RGB32))
    painter.end()
    # down and up again: a soft edge, so no seam shows around the face
    small = union.scaled(max(1, width // 24), max(1, height // 24), Qt.IgnoreAspectRatio,
                         Qt.SmoothTransformation)
    return small.scaled(width, height, Qt.IgnoreAspectRatio,
                        Qt.SmoothTransformation).convertToFormat(QImage.Format_Grayscale8)


def texture_radius(faces):
    """The high-pass radius for the faces' fine grain: about 1/80 of the largest face."""
    side = max(max(box[2], box[3]) for box, _ in faces)
    return max(3, min(20, round(side / 80)))


def _original_look(doc, original, faces, tone, texture):
    """The original faces over the new ones: hue and saturation (Color mode) and fine grain
    (high-passed, Overlay mode), each an editable layer limited to the faces."""
    from krita import Krita
    width, height = doc.width(), doc.height()
    area = _faces_mask(faces, width, height)
    if tone:
        layer = _krita.add_top_layer(doc, TONE_LAYER, original)
        layer.setBlendingMode("color")
        nodes.add_transparency_mask(doc, layer, f"{TONE_LAYER} area", area)
    if texture:
        layer = _krita.add_top_layer(doc, TEXTURE_LAYER, original)
        high_pass = Krita.instance().filter("gaussianhighpass")
        config = high_pass.configuration()
        config.setProperty("blurAmount", texture_radius(faces))
        high_pass.setConfiguration(config)
        high_pass.apply(layer, 0, 0, width, height)
        doc.waitForDone()
        layer.setBlendingMode("overlay")
        nodes.add_transparency_mask(doc, layer, f"{TEXTURE_LAYER} area", area)
    doc.refreshProjection()
