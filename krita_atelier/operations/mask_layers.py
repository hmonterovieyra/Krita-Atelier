"""Refine edge on a mask layer: feather, harden or shift the edge of what a mask layer holds
(its alpha is the mask), from the mask as it was when refining started, so moving a slider back
gives the mask back (workbench.mask_edges).

The blurs are Krita's Gaussian blur on the layer itself: it blurs the alpha too, and evenly (Qt's
shrink-and-grow blur left an edge on its grid almost hard, so shrinking did nothing there).

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtCore import QByteArray
from PyQt5.QtGui import QColor, QImage

from dataclasses import dataclass

from ..comfyui import workflows as wf
from ..workbench import mask_edges as me
from ..workbench import mask_pieces as mp
from ..workbench import nodes
from . import _krita, sources


@dataclass
class Piece:
    """One detection of a mask on its own: its label, its box in the mask's rect and its mask
    cut to that box (Grayscale8); `included` while it is part of the mask."""
    label: str
    box: tuple
    mask: QImage
    included: bool = True


def piece_of(label, mask, bbox, rect, pad=2):
    """A Piece from a detection's mask (Grayscale8 of the rect's size) and its box, or None
    when the box is empty."""
    if not bbox:
        return None
    x, y, w, h = bbox
    x0, y0 = max(0, int(x) - pad), max(0, int(y) - pad)
    x1 = min(rect[2], int(x + w) + pad + 1)
    y1 = min(rect[3], int(y + h) + pad + 1)
    if x1 <= x0 or y1 <= y0:
        return None
    box = (x0, y0, x1 - x0, y1 - y0)
    return Piece(label, box, mask.copy(*box).convertToFormat(QImage.Format_Grayscale8))


def _region(rect, box):
    return (rect[0] + box[0], rect[1] + box[1], box[2], box[3])


def alpha(layer, rect):
    """The mask a layer holds in `rect`: its alpha, one byte per pixel."""
    x, y, w, h = rect
    return bytes(layer.pixelData(x, y, w, h))[3::4]


def write(layer, rect, mask, colour):
    """The mask layer holds `mask` (one byte per pixel of `rect`) in its `colour`."""
    _write(layer, rect, mask, colour)


def _write(layer, rect, mask, colour):
    x, y, w, h = rect
    image = QImage(w, h, QImage.Format_ARGB32)
    image.fill(QColor(*colour))
    image.setAlphaChannel(nodes.gray_image(mask, w, h))
    layer.setPixelData(QByteArray(nodes.bgra_bytes(image.convertToFormat(QImage.Format_ARGB32))),
                       x, y, w, h)


def refine(doc, layer, rect, base, values, colour):
    """Write `base` refined by `values` (mask_edges.CONTROLS) into the mask layer, in its
    `colour` (r, g, b); returns the new mask."""
    x, y, w, h = rect
    mask = base
    for kind, arg in me.steps(values, max(w, h)):
        if kind == "blur":
            _write(layer, rect, mask, colour)
            blur = nodes.configured_filter("gaussian blur", {"horizRadius": arg,
                                                             "vertRadius": arg,
                                                             "lockAspect": True})
            blur.apply(layer, x, y, w, h)
            doc.waitForDone()
            mask = alpha(layer, rect)
        else:
            mask = mask.translate(arg)
    _write(layer, rect, mask, colour)
    doc.refreshProjection()
    return mask


def _blurred_alpha(doc, layer, region, radius):
    blur = nodes.configured_filter("gaussian blur", {"horizRadius": radius, "vertRadius": radius,
                                                     "lockAspect": True})
    blur.apply(layer, *region)
    doc.waitForDone()
    return alpha(layer, region)


def _cut(mask, width, box):
    x, y, w, h = box
    return b"".join(mask[(y + row) * width + x:(y + row) * width + x + w] for row in range(h))


def _paste(mask, width, box, part):
    out = bytearray(mask)
    x, y, w, h = box
    for row in range(h):
        out[(y + row) * width + x:(y + row) * width + x + w] = part[row * w:(row + 1) * w]
    return bytes(out)


def follow_photo(doc, layer, rect, base, colour, engine=None, settings=None):
    """Follow the photo: BiRefNet (ComfyUI, comfyui_nodes/atelier_birefnet) mattes the photo
    around the mask `base` (its box grown, mask_edges.crop_box) and its alpha takes over in the
    band around the mask's edge (mask_edges.follow); the mask layer holds the result, in its
    `colour`, which is returned."""
    engine, settings = _krita.defaults(engine, settings)
    has_node = getattr(engine, "has_node", None)
    if has_node is None or not has_node(wf.BIREFNET_NODE):
        raise ValueError("BiRefNet is not installed in ComfyUI: see comfyui_nodes/atelier_birefnet")
    x, y, w, h = rect
    box = _krita.off_gui(engine, me.crop_box, base, w, h)
    if box is None:
        raise ValueError("the mask is empty: nothing to follow")
    region = (x + box[0], y + box[1], box[2], box[3])
    with _krita.scratch() as folder:
        photo = sources.photo_projection(doc, hide=[layer])  # never the mask shown over it
        image = _krita.upload(engine, photo.copy(*region), folder, "refine", "photo")
    graph, save = wf.birefnet(image)
    result = engine.run_nodes(graph, timeout=settings.timeout)
    if result.error is not None:
        raise RuntimeError(f"ComfyUI job failed: {result.error[1]}")
    matte = QImage.fromData(engine.download(result.outputs[save][0]), "PNG")
    matte = nodes.gray_bytes(_krita.scaled(matte, box[2], box[3]))
    _write(layer, rect, base, colour)  # the band is the blur of the mask as it was
    near = _blurred_alpha(doc, layer, region, me.follow_band(max(box[2], box[3])))
    part = _krita.off_gui(engine, me.follow, _cut(base, w, box), near, matte)
    mask = _paste(base, w, box, part)
    _write(layer, rect, mask, colour)
    doc.refreshProjection()
    return mask


def set_piece(doc, layer, rect, piece, include, colour):
    """Take `piece` out of the mask layer or put it back, leaving what was painted or erased
    elsewhere; returns the piece, marked."""
    region = _region(rect, piece.box)
    now = alpha(layer, region)
    _write(layer, region, mp.toggled(now, nodes.gray_bytes(piece.mask), include), colour)
    doc.refreshProjection()
    piece.included = include
    return piece


def touched(base, layer, rect, pieces):
    """The indexes of the included `pieces` the eraser touched since the mask was `base` (its
    alpha over the whole rect)."""
    width = rect[2]
    out = []
    for index, piece in enumerate(pieces):
        if not piece.included:
            continue
        x, y, w, h = piece.box
        before = b"".join(base[(y + row) * width + x:(y + row) * width + x + w] for row in range(h))
        if mp.touched(before, alpha(layer, _region(rect, piece.box)),
                      nodes.gray_bytes(piece.mask)):
            out.append(index)
    return out
