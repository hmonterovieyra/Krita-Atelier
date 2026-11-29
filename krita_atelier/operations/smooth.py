"""Remove -> Smooth artifacts: find what is left on smooth surfaces and fill it from around, with
no AI and no ComfyUI.

1. `find`: spots on smooth surfaces (imaging.artifacts) are painted into the "smooth" mark,
   added to what is painted; it searches the active selection, or the whole picture. Each pass
   fills what it found before looking again, so a bundle of lines is caught piece by piece.
2. `smooth`: the mark (or the selection) is filled from its edges inwards (push-pull: the
   picture is halved until the holes are gone, then grown back with the known pixels on top),
   the picture's own grain is put back, and the result goes on a "Smoothed" layer limited by a
   transparency mask. A sky becomes a clean gradient; textured areas look smeared (that is what
   Remove and Clean up are for).

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPainter

from ..imaging import artifacts as art
from ..vision import detect
from ..workbench import nodes
from ..workbench.compose import add_refine_layer
from . import _krita, jobs, mark, masked, preview

OPERATION = "smooth"
LAYER = ("Smoothed", "Smoothed area")
GROW = 3  # px the mark is grown by when it is filled: the soft edges of a line go too
FEATHER = 2  # px of soft edge where the filled layer meets the picture
MODEL = "krita"  # recipes: no checkpoint, no sampler


def _maps(image):
    """(detail, fine detail, texture) bytes of a picture."""
    gray = image.convertToFormat(QImage.Format_Grayscale8)
    w, h = gray.width(), gray.height()
    detail = nodes.difference(gray, nodes.blurred(gray, art.DETAIL_SCALE))
    fine = nodes.difference(gray, nodes.blurred(gray, art.FINE_SCALE))
    share = nodes.gray_image(art.texture_bytes(fine), w, h)
    return detail, fine, nodes.gray_bytes(nodes.blurred(share, art.TEXTURE_SCALE))


def _grown(mask, w, h, scale=art.GROW_SCALE):
    """The mask grown by about `scale` pixels (anything the blur reaches)."""
    blurred = nodes.gray_bytes(nodes.blurred(nodes.gray_image(mask, w, h), scale))
    return blurred.translate(bytes([0] + [255] * 255))


def fill(image, mask, smooth_sources=True):
    """`image` with the pixels under `mask` (Grayscale8, 255 = fill) filled from around. With
    `smooth_sources` only smooth pixels feed the fill: lines left outside the mask (a bundle not
    marked yet) and the soft halo around them would otherwise be averaged into grey smudges. Skin
    is all fine texture: there that rule took skin from far away, of another tone (Portrait's
    healing passes False)."""
    w, h = image.width(), image.height()
    holes = image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    unknown = nodes.gray_bytes(mask).translate(bytes([0] + [255] * 255))
    if smooth_sources:
        gray = image.convertToFormat(QImage.Format_Grayscale8)
        lines = _grown(art.rough(nodes.difference(gray, nodes.blurred(gray, art.DETAIL_SCALE))),
                       w, h)
        unknown = art.union(unknown, lines)
    alpha = QImage(unknown, w, h, w, QImage.Format_Alpha8).copy()
    painter = QPainter(holes)
    painter.setCompositionMode(QPainter.CompositionMode_DestinationOut)
    painter.drawImage(0, 0, alpha)
    painter.end()
    levels = [holes]
    while min(levels[-1].width(), levels[-1].height()) > 1:
        top = levels[-1]
        levels.append(top.scaled(max(1, top.width() // 2), max(1, top.height() // 2),
                                 Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    result = _opaque(levels[-1])
    for level in reversed(levels[:-1]):
        grown = result.scaled(level.width(), level.height(), Qt.IgnoreAspectRatio,
                              Qt.SmoothTransformation)
        result = _known_over(_opaque(grown), level)
    # only the mask changes: lines outside it were left out of the fill, not removed
    outside = image.convertToFormat(QImage.Format_ARGB32)
    outside.setAlphaChannel(nodes.gray_image(nodes.gray_bytes(mask).translate(_INVERT), w, h))
    result = result.convertToFormat(QImage.Format_ARGB32)
    painter = QPainter(result)
    painter.drawImage(0, 0, outside)
    painter.end()
    return result


_INVERT = bytes(255 - v for v in range(256))
def _known_over(fill_image, level):
    """The known pixels of `level` (premultiplied, holes transparent) over the fill."""
    painter = QPainter(fill_image)
    painter.drawImage(0, 0, level)
    painter.end()
    return _opaque(fill_image)


def _opaque(image):
    """`image` (premultiplied) with its averaged colour kept and its alpha made full: a pixel
    half covered by the known ones is their colour, not that colour half mixed with black.
    (RGB32 keeps the unpremultiplied colour; setAlphaChannel would multiply the old alpha.)"""
    return image.convertToFormat(QImage.Format_RGB32).convertToFormat(
        QImage.Format_ARGB32_Premultiplied)


def _working(image):
    w, h = image.width(), image.height()
    side = max(w, h)
    if side <= art.WORKING_SIDE:
        return image
    return image.scaled(max(1, w * art.WORKING_SIDE // side), max(1, h * art.WORKING_SIDE // side),
                        Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def find(doc, selection=None, on_progress=None):
    """Paint the spots on smooth surfaces (inside `selection`, else everywhere) into the smooth
    mark; returns the share of the picture marked (0.0 when nothing was found: the mark is left
    as it was)."""
    with preview.hidden(doc):
        canvas = detect._canvas(doc)
    work = _working(canvas)
    w, h = work.width(), work.height()
    area = None
    if selection is not None and selection.width() > 0 and selection.height() > 0:
        full = _krita.softened_mask(selection, (0, 0, doc.width(), doc.height()), 0, 0)
        area = nodes.gray_bytes(_krita.scaled(full, w, h))
    found = bytes(w * h)
    for _ in range(art.PASSES):
        detail, _fine, texture = _maps(work)
        spots = art.spots(detail, texture, area)
        if 255 not in spots:
            break
        spots = _grown(spots, w, h)
        found = art.union(found, spots)
        work = fill(work, nodes.gray_image(spots, w, h))
    marked = found.count(255) / (w * h)
    if marked:
        mask = _krita.scaled(nodes.gray_image(found, w, h), doc.width(), doc.height())
        mark.mark_from_masks(doc, OPERATION, [mask])
    return marked


def with_grain(image, filled, seed):
    """Overlay the picture's own grain (measured on its smooth parts) over the filled image."""
    _detail, fine, texture = _maps(_working(image))
    amount = art.grain_amount(fine, texture)
    if amount:
        w, h = filled.width(), filled.height()
        noise = nodes.gray_image(art.grain_bytes(w * h, amount, seed), w, h)
        painter = QPainter(filled)
        painter.setCompositionMode(QPainter.CompositionMode_Overlay)
        painter.drawImage(0, 0, noise.convertToFormat(QImage.Format_RGB32))
        painter.end()
    return filled, amount


def smooth(doc, selection, seed=None, settings=None, on_progress=None):
    """Fill the smooth mark (or the selection) from around on a "Smoothed" layer; the mark is
    consumed."""
    masked.check_selection(selection, "smooth needs a mark or a selection over the artifacts")
    settings = settings or jobs.OperationSettings()
    seed = art.GRAIN_SEED if seed is None else seed
    full = (0, 0, doc.width(), doc.height())
    with mark.hidden_marks(doc, OPERATION), preview.hidden(doc):
        canvas = _krita.projection(doc)
        filled = fill(canvas, _krita.softened_mask(selection, full, GROW, 0))
        filled, grain = with_grain(canvas, filled, seed)
        layer = add_refine_layer(doc, filled, _krita.softened_mask(selection, full, GROW, FEATHER),
                                 name=LAYER[0], mask_name=LAYER[1])
    mark.discard_mark(doc, OPERATION)
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    recipe = jobs.build_recipe(OPERATION, "", None, settings, seed,
                               {"selection": list(bbox), "grow": GROW, "feather": FEATHER, "grain": grain},
                               model=MODEL)
    return _krita.finish(doc, layer, recipe, [], settings)
