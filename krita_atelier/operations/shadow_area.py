"""Remove with its shadow: the marked area grown by where the object's shadow falls on the
ground, away from the light (workbench.shadow, the geometry of Integrate's contact shadow), so
the fill takes the shadow away with the object.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from krita import Selection
from PyQt5.QtCore import QByteArray
from PyQt5.QtGui import QImage

from ..workbench import nodes
from ..workbench import shadow as shadows
from . import _krita, plan

SIDE = 512  # the shadow is found at this long side at most
GROW = 40  # the shadow's area grown by the object's height / this (its soft edge goes too)


def with_shadow(doc, selection, light_from):
    """A new selection: `selection` plus where its object's shadow falls lit from `light_from`."""
    x, y, w, h = selection.x(), selection.y(), selection.width(), selection.height()
    if w <= 0 or h <= 0:
        raise ValueError("removing a shadow needs a mark or a selection")
    pad = max(4, round(h / GROW))
    left, top = max(0, x - round(shadows.LENGTH * h) - pad), max(0, y - pad)
    right = min(doc.width(), x + w + round(shadows.LENGTH * h) + pad)
    bottom = min(doc.height(), y + h + round(shadows.BACK * h) + pad)
    rw, rh = right - left, bottom - top
    region = bytes(selection.pixelData(left, top, rw, rh))
    sw, sh = plan.fit_long_side(rw, rh, min(SIDE, max(rw, rh)), multiple=1)
    small = nodes.gray_bytes(_krita.scaled(nodes.gray_image(region, rw, rh), sw, sh)
                             .convertToFormat(QImage.Format_Grayscale8))
    zone = nodes.gray_image(shadows.zone(small, sw, sh, light_from), sw, sh)
    zone = nodes.blurred(_krita.scaled(zone, rw, rh).convertToFormat(QImage.Format_Grayscale8),
                         pad)
    grown = nodes.gray_bytes(zone.convertToFormat(QImage.Format_Grayscale8)).translate(
        bytes([0] + [255] * 255))
    union = bytes(map(max, region, grown))
    out = Selection()
    out.setPixelData(QByteArray(union), left, top, rw, rh)
    return out
