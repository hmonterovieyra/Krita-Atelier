"""Finishing with Krita's own filters: focus, depth of field, tone, grain and vignette.

Each effect is a new named layer, so the user can hide, reorder, soften or delete it:

- focus and depth of field copy the current composite and apply Krita's Unsharp / Gaussian blur to
  the copy, limited by a transparency mask from the subject mask (sharp inside, blurred outside);
- tone lifts the shadows with Krita's Levels (a gamma above 1) and compresses the white point: a
  local tone curve, since Krita has no true HDR operator among its scriptable filters;
- vignette is a live black layer in Multiply mode with a radial mask;
- grain is a seeded noise layer in Overlay mode.

Krita 5.3 filter layers do not apply their filter reliably in scripts (measured: no visible change
with Gaussian blur, Levels or a mask), so focus, depth of field and tone bake the filter into a new
copy layer instead. The copies snapshot the composite at that moment; the masks stay editable.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
import random
from dataclasses import dataclass

from PyQt5.QtGui import QColor, QImage

from ..workbench import nodes
from . import _krita, plan

FOCUS = "Atelier focus"
DEPTH_OF_FIELD = "Atelier depth of field"
TONE = "Atelier tone"
GRAIN = "Atelier grain"
VIGNETTE = "Atelier vignette"
NAMES = (FOCUS, DEPTH_OF_FIELD, TONE, GRAIN, VIGNETTE)

FOCUS_FILTER = ("unsharp", {"amount": 1.0, "halfSize": 3, "threshold": 0, "lightnessOnly": False})
DOF_FILTER = ("gaussian blur", {"horizRadius": 16, "vertRadius": 16, "lockAspect": True})
TONE_FILTER = ("levels", {"gammavalue": 1.4, "outblackvalue": 0, "outwhitevalue": 250})
VIGNETTE_OPACITY = 120
GRAIN_OPACITY = 90
GRAIN_AMOUNT = 28  # grey levels of noise around mid grey
GRAIN_SEED = 7


@dataclass(frozen=True)
class Finishing:
    focus: bool = False
    depth_of_field: bool = False
    tone: bool = False
    grain: bool = False
    vignette: bool = False


def _top_level(doc):
    return [node for node in doc.rootNode().childNodes() if node.type() != "selectionmask"]


def clear_finishing(doc):
    """Remove our finishing layers (only ours); False when there were none."""
    removed = False
    for node in _top_level(doc):
        if node.name() in NAMES:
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


def _mask_image(doc, area):
    return QImage(bytes(area), doc.width(), doc.height(), doc.width(), QImage.Format_Grayscale8).copy()


def _solid(doc, color):
    image = QImage(doc.width(), doc.height(), QImage.Format_ARGB32)
    image.fill(QColor(*color))
    return image


def _noise(doc, seed=GRAIN_SEED, amount=GRAIN_AMOUNT):
    rng = random.Random(seed)
    image = QImage(doc.width(), doc.height(), QImage.Format_ARGB32)
    for y in range(doc.height()):
        for x in range(doc.width()):
            value = 128 + rng.randint(-amount, amount)
            image.setPixelColor(x, y, QColor(value, value, value))
    return image


def _filtered_copy(doc, name, above, filter_name, properties, area=None):
    """New layer with the current composite, its filter applied and an optional mask."""
    image = _krita.projection(doc).copy()
    layer = nodes.add_paint_layer(doc, doc.rootNode(), name, image, above=above)
    if area is not None:
        nodes.add_transparency_mask(doc, layer, "Finishing area", _mask_image(doc, area))
    nodes.apply_filter(doc, layer, filter_name, properties)
    doc.refreshProjection()
    return layer


def apply_finishing(doc, options, subject_mask=None):
    """Add (or replace) the finishing layers for `options`; returns the created layers by name."""
    if (options.focus or options.depth_of_field) and subject_mask is None:
        raise ValueError("focus and depth of field need the subject mask from the segmentation")
    area = subject_area(doc, subject_mask) if subject_mask is not None else None
    clear_finishing(doc)
    top = _top_level(doc)
    above = top[-1] if top else None
    layers = {}

    def keep(layer):
        nonlocal above
        above = layer
        layers[layer.name()] = layer
        return layer

    if options.tone:
        keep(_filtered_copy(doc, TONE, above, *TONE_FILTER))
    if options.focus:
        keep(_filtered_copy(doc, FOCUS, above, *FOCUS_FILTER, area=area))
    if options.depth_of_field:
        keep(_filtered_copy(doc, DEPTH_OF_FIELD, above, *DOF_FILTER, area=plan.invert_mask(area)))
    if options.vignette:
        layer = nodes.add_paint_layer(doc, doc.rootNode(), VIGNETTE, _solid(doc, (0, 0, 0)), above=above)
        nodes.style(layer, blend="multiply", opacity=VIGNETTE_OPACITY)
        nodes.add_transparency_mask(doc, layer, "Finishing area",
                                    _mask_image(doc, plan.radial_mask(doc.width(), doc.height())))
        keep(layer)
        doc.refreshProjection()
    if options.grain:
        layer = nodes.add_paint_layer(doc, doc.rootNode(), GRAIN, _noise(doc), above=above)
        nodes.style(layer, blend="overlay", opacity=GRAIN_OPACITY)
        keep(layer)
        doc.refreshProjection()
    doc.refreshProjection()
    return layers
