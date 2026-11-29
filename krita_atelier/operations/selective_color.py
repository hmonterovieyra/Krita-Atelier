"""Selective colour with Krita's own blend modes: two live, named top-level layers.

A neutral-grey layer in Saturation mode desaturates everything under it, and a brown layer in
Color mode adds the sepia tone. Each one can carry its own transparency mask, so chosen objects
keep their colour (the spec example: everything in black and white except the red cards).

The layers must sit at the top level: inside a Krita group a blend layer does not see the image
below the group (measured: 128 grey instead of the 183 luminosity-preserving grey). Nothing is
destructive: deleting or hiding the layers brings the colour back, and user layers are untouched.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtGui import QColor, QImage

from ..workbench import nodes
from . import plan

DESATURATE = "Atelier desaturate"
SEPIA_TINT = "Atelier sepia tint"
LAYERS = (DESATURATE, SEPIA_TINT)
MODES = ("full", "bw", "sepia", "per_object")
GRAY = (128, 128, 128)
SEPIA = (139, 90, 43)
SEPIA_OPACITY = 166  # 65 % of the tint over the desaturated image


def _solid(width, height, color):
    image = QImage(width, height, QImage.Format_ARGB32)
    image.fill(QColor(*color))
    return image


def _top_level(doc):
    return [node for node in doc.rootNode().childNodes() if node.type() != "selectionmask"]


def clear_colour(doc):
    """Remove our colour layers (only ours); False when there were none."""
    removed = False
    for node in _top_level(doc):
        if node.name() in LAYERS:
            node.remove()
            removed = True
    if removed:
        doc.refreshProjection()
    return removed


def colour_area(doc, masks, keep_in_colour=True):
    """Grayscale mask of where the effect applies (white).

    `masks` are document-sized grayscale images of the objects the user picked. With
    `keep_in_colour` (the spec example) the effect is hidden on those objects, so they stay in
    colour; without it the effect applies only to them."""
    width, height = doc.width(), doc.height()
    grays = []
    for mask in masks:
        if mask.width() != width or mask.height() != height:
            raise ValueError(f"object mask must be {width}x{height}, got {mask.width()}x{mask.height()}")
        grays.append(nodes.gray_bytes(mask))
    union = plan.union_masks(width, height, grays)
    return plan.invert_mask(union) if keep_in_colour else union


def _add_layer(doc, name, color, blend, above, mask_area, opacity=255):
    width, height = doc.width(), doc.height()
    layer = nodes.add_paint_layer(doc, doc.rootNode(), name, _solid(width, height, color), above=above)
    nodes.style(layer, blend=blend, opacity=opacity)
    if mask_area is not None:
        mask = QImage(bytes(mask_area), width, height, width, QImage.Format_Grayscale8).copy()
        nodes.add_transparency_mask(doc, layer, "Colour area", mask)
    return layer


def apply_color(doc, mode="bw", masks=(), keep_in_colour=True):
    """Add (or replace) the colour layers for this mode; returns the created layers."""
    if mode not in MODES:
        raise ValueError(f"unknown colour mode {mode!r}; expected one of {MODES}")
    if mode == "full":
        clear_colour(doc)
        return []
    if mode == "per_object" and not masks:
        raise ValueError("per-object colour needs the masks of the objects to keep in colour")
    area = colour_area(doc, masks, keep_in_colour) if mode == "per_object" else None
    clear_colour(doc)
    top = _top_level(doc)
    above = top[-1] if top else None
    layers = [_add_layer(doc, DESATURATE, GRAY, "saturation", above, area)]
    if mode == "sepia":
        layers.append(_add_layer(doc, SEPIA_TINT, SEPIA, "color", layers[0], area,
                                 opacity=SEPIA_OPACITY))
    doc.refreshProjection()
    return layers
