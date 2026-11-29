"""Finishing with Krita's own filters: focus, depth of field, tone, grain and vignette.

Each effect is a new named layer, so the user can hide, reorder, soften or delete it:

- focus copies the current composite sharpened by unsharp masking (_sharpened) and depth of field
  the composite under Krita's Gaussian blur, each limited by a transparency mask from the subject
  mask (focus sharpens inside it, depth of field blurs outside it);
- tone lifts the shadows with Krita's Levels (a gamma above 1) and compresses the white point: a
  local tone curve, since Krita has no true HDR operator among its scriptable filters;
- vignette is a live black layer in Multiply mode with a radial mask;
- grain is a seeded noise layer in Overlay mode.

Focus, depth of field and tone bake the filter into a new copy layer. (They were written when
filter layers seemed not to apply in scripts; the cause was the empty selection they were created
with, see nodes.add_filter_layer and operations.develop.) The copies snapshot the composite at
that moment; the masks stay editable.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from dataclasses import dataclass, field

from PyQt5.QtGui import QImage

from .. import export_names
from ..comfyui import workflows as wf
from ..workbench import nodes
from . import _krita, plan, progress

DEPTH_WORKING_SIDE = 1024  # the blur mask is worked out at most this long, then scaled back

FOCUS = "Atelier focus"
DEPTH_OF_FIELD = "Atelier depth of field"
TONE = "Atelier tone"
GRAIN = "Atelier grain"
VIGNETTE = "Atelier vignette"
NAMES = (FOCUS, DEPTH_OF_FIELD, TONE, GRAIN, VIGNETTE)

FILTERS = {"depth_of_field": "gaussian blur", "tone": "levels"}  # Focus: _sharpened
# each effect's values at a strength: plan.finishing_settings (100 % is the effect as first tuned)
GRAIN_AMOUNT = 28  # grey levels of noise around mid grey
GRAIN_SEED = 7


@dataclass(frozen=True)
class Finishing:
    focus: bool = False
    depth_of_field: bool = False
    tone: bool = False
    grain: bool = False
    vignette: bool = False
    strength: dict = field(default_factory=dict)  # effect -> percent; a missing effect is 100


def _settings(options, effect):
    """plan.finishing_settings at the strength `options` gives `effect` (100 when it has none:
    a caller that sets no strength gets the effect as before)."""
    strength = getattr(options, "strength", None) or {}
    return plan.finishing_settings(effect, strength.get(effect, 100))


def clear_finishing(doc):
    """Remove our finishing layers (only ours); False when there were none."""
    removed = False
    for node in nodes.top_level(doc):
        if export_names.untag(node.name())[0] in NAMES:  # tagged with its image too
            node.remove()
            removed = True
    if removed:
        doc.refreshProjection()
    return removed


def subject_area(doc, mask):
    """Gray bytes of a document-sized mask (the area to keep sharp)."""
    if mask.width() != doc.width() or mask.height() != doc.height():
        raise ValueError(f"subject mask must be {doc.width()}x{doc.height()}, "
                         f"got {mask.width()}x{mask.height()}")
    return nodes.gray_bytes(mask)


VIGNETTE_WORKING_SIDE = 512  # the vignette's smooth ramp is worked out this small and scaled up


def _noise(doc, engine=None, seed=GRAIN_SEED, amount=GRAIN_AMOUNT):
    """Grey noise around mid grey at document size (it was set pixel by pixel: 22 s on a
    12-megapixel photo; now built as bytes, off the GUI thread when the job has one)."""
    width, height = doc.width(), doc.height()
    grey = _krita.off_gui(engine, plan.noise_bytes, width * height, seed, amount)
    return nodes.gray_image(grey, width, height).convertToFormat(QImage.Format_ARGB32)


def _vignette_area(doc):
    """The vignette mask (plan.radial_mask) worked out at most VIGNETTE_WORKING_SIDE long and
    scaled up smoothly: a soft ramp loses nothing (4 s on a 12-megapixel photo at full size)."""
    width, height = doc.width(), doc.height()
    scale = min(1.0, VIGNETTE_WORKING_SIDE / max(width, height))
    small = (max(1, round(width * scale)), max(1, round(height * scale)))
    image = nodes.gray_image(plan.radial_mask(*small), *small)
    return nodes.gray_bytes(_krita.scaled(image, width, height))


def _filtered_copy(doc, name, above, filter_name, properties, area=None):
    """New layer with the current composite, its filter applied and an optional mask."""
    image = _krita.projection(doc).copy()
    layer = nodes.add_paint_layer(doc, doc.rootNode(), name, image, above=above)
    if area is not None:
        nodes.add_transparency_mask(doc, layer, "Finishing area", nodes.mask_image(doc, area))
    nodes.apply_filter(doc, layer, filter_name, properties)
    doc.refreshProjection()
    return layer


def _sharpened(doc, above, settings):
    """The composite sharpened by unsharp masking: original + amount x (original - blurred).
    Krita's own Unsharp filter, run from a script, ignored its amount and blurred the picture,
    so the detail is made with its Gaussian blur and the Grain extract / Grain merge blend modes
    on working layers (no numpy in Krita's Python), read back from the projection, then removed."""
    base = _krita.projection(doc).copy()
    root, working = doc.rootNode(), []
    try:
        blurred = nodes.add_paint_layer(doc, root, FOCUS + " (working)", base.copy(), above=above)
        working.append(blurred)
        radius = settings["radius"]
        nodes.apply_filter(doc, blurred, "gaussian blur",
                           {"horizRadius": radius, "vertRadius": radius, "lockAspect": True})
        nodes.style(blurred, blend="grain_extract")
        detail = _krita.projection(doc).copy()  # original - blurred + mid grey
        blurred.remove()
        working.remove(blurred)
        # grain merge adds the detail at the layer's opacity: two layers reach twice the detail
        for _ in range(2):
            layer = nodes.add_paint_layer(doc, root, FOCUS + " (working)", detail.copy(),
                                          above=above)
            nodes.style(layer, blend="grain_merge",
                        opacity=min(255, round(255 * settings["amount"] / 2)))
            working.append(layer)
        return _krita.projection(doc).copy()
    finally:
        for layer in working:
            layer.remove()
        doc.refreshProjection()


def depth_ready(engine):
    """True when the server lists DA3-Small; False on any failure (no ComfyUI, an engine that
    cannot list it): Depth of field then blurs everything outside the subject alike."""
    listing = getattr(engine, "depth3_models", None)
    try:
        return listing is not None and wf.DEPTH3_MODEL in listing()
    except Exception:  # noqa: BLE001 - a missing depth model is never an error
        return False


def depth_area(doc, subject_mask, engine=None, settings=None):
    """Depth of field's blur mask (document-sized gray bytes) from DA3-Small's depth and SAM's
    sky through ComfyUI: sharp at the subject's depth, more blur the further away
    (plan.depth_blur_area), worked out at DEPTH_WORKING_SIDE and scaled back."""
    subject_area(doc, subject_mask)  # the same size check as apply_finishing
    engine, settings = _krita.defaults(engine, settings)
    width, height = doc.width(), doc.height()
    scale = min(1.0, DEPTH_WORKING_SIDE / max(width, height))
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    with _krita.scratch() as folder:
        image = _krita.upload(engine, _krita.projection(doc), folder, "finishing", "depth")
    graph, saves = wf.depth_map(image)
    result = engine.run_nodes(graph, timeout=settings.timeout)
    if result.error is not None:
        raise RuntimeError(f"ComfyUI job failed: {result.error[1]}")

    def gray(image):
        return nodes.gray_bytes(_krita.scaled(image, *size))

    maps = {key: gray(QImage.fromData(engine.download(result.outputs[save][0]), "PNG"))
            for key, save in saves.items()}
    small = _krita.off_gui(engine, plan.depth_blur_area, maps["depth"], gray(subject_mask),
                           maps["sky"])
    return nodes.gray_bytes(_krita.scaled(nodes.gray_image(small, *size), width, height))


EFFECTS = ("tone", "focus", "depth_of_field", "vignette", "grain")  # in the order they are made


def apply_finishing(doc, options, subject_mask=None, depth_area=None, on_progress=None,
                    engine=None):
    """Add (or replace) the finishing layers for `options`; returns the created layers by name.
    Depth of field blurs by `depth_area` (from depth_area()) when given, otherwise everything
    outside the subject alike. Each chosen effect is a stage for `on_progress`; Krita repaints
    between them."""
    if (options.focus or options.depth_of_field) and subject_mask is None:
        raise ValueError("focus and depth of field need the subject mask from the segmentation")
    area = subject_area(doc, subject_mask) if subject_mask is not None else None
    clear_finishing(doc)
    top = nodes.top_level(doc)
    above = top[-1] if top else None
    layers = {}

    def keep(layer):
        nonlocal above
        above = layer
        layers[layer.name()] = layer
        return layer

    stages = progress.Stages(on_progress, [key for key in EFFECTS if getattr(options, key)])

    def stage(key):
        stages.start(key)
        _krita.breathe()  # the bar and its label are drawn before the effect is made

    if options.tone:
        stage("tone")
        keep(_filtered_copy(doc, TONE, above, FILTERS["tone"], _settings(options, "tone")))
    if options.focus:
        stage("focus")
        layer = nodes.add_paint_layer(doc, doc.rootNode(), FOCUS,
                                      _sharpened(doc, above, _settings(options, "focus")),
                                      above=above)
        nodes.add_transparency_mask(doc, layer, "Finishing area", nodes.mask_image(doc, area))
        keep(layer)
        doc.refreshProjection()
    if options.depth_of_field:
        stage("depth_of_field")
        blur = depth_area if depth_area is not None else plan.invert_mask(area)
        keep(_filtered_copy(doc, DEPTH_OF_FIELD, above, FILTERS["depth_of_field"],
                             _settings(options, "depth_of_field"), area=blur))
    if options.vignette:
        stage("vignette")
        layer = nodes.add_paint_layer(doc, doc.rootNode(), VIGNETTE,
                                  nodes.solid(doc.width(), doc.height(), (0, 0, 0)), above=above)
        nodes.style(layer, blend="multiply", opacity=_settings(options, "vignette")["opacity"])
        nodes.add_transparency_mask(doc, layer, "Finishing area",
                                    nodes.mask_image(doc, _vignette_area(doc)))
        keep(layer)
        doc.refreshProjection()
    if options.grain:
        stage("grain")
        layer = nodes.add_paint_layer(doc, doc.rootNode(), GRAIN, _noise(doc, engine), above=above)
        nodes.style(layer, blend="overlay", opacity=_settings(options, "grain")["opacity"])
        keep(layer)
        doc.refreshProjection()
    doc.refreshProjection()
    return layers
