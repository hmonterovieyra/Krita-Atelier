"""Reading and writing masks, the one way: the active selection, a mask layer's alpha, and a
mask written into a layer in its colour (added to what it holds, or instead of it).

A mask is one byte per pixel (0 outside, 255 inside, graded between) over a rect; mask layers
are 8-bit paint layers whose alpha is the mask and whose colour says which mask it is.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtCore import QByteArray
from PyQt5.QtGui import QColor, QImage, QPainter

from ..workbench import nodes


def nonempty(selection):
    """True for a selection that holds something (Krita gives an empty one 0 x 0)."""
    return selection is not None and selection.width() > 0 and selection.height() > 0


def active_selection(doc):
    """The document's selection, or None when there is none or it is empty."""
    selection = doc.selection()
    return selection if nonempty(selection) else None


def selection_bytes(doc):
    """The active selection as document-sized mask bytes, or None without one."""
    selection = active_selection(doc)
    if selection is None:
        return None
    return bytes(selection.pixelData(0, 0, doc.width(), doc.height()))


def selection_image(doc):
    """The active selection as a document-sized Grayscale8 QImage, or None without one."""
    data = selection_bytes(doc)
    if data is None:
        return None
    return QImage(data, doc.width(), doc.height(), doc.width(), QImage.Format_Grayscale8).copy()


def alpha(layer, rect):
    """The mask a layer holds in `rect` (x, y, w, h): its alpha, one byte per pixel."""
    x, y, w, h = rect
    return bytes(layer.pixelData(x, y, w, h))[3::4]


def write(layer, rect, mask, colour, add=False):
    """The layer holds `mask` (bytes over `rect`) in its `colour` (r, g, b): instead of what it
    held there, or over it with `add`."""
    x, y, w, h = rect
    paint = QImage(w, h, QImage.Format_ARGB32)
    paint.fill(QColor(*colour))
    paint.setAlphaChannel(nodes.gray_image(bytes(mask), w, h))
    if add:
        current = QImage(bytes(layer.pixelData(x, y, w, h)), w, h, w * 4,
                         QImage.Format_ARGB32).copy()
        painter = QPainter(current)
        painter.drawImage(0, 0, paint)
        painter.end()
        paint = current
    layer.setPixelData(QByteArray(nodes.bgra_bytes(paint.convertToFormat(QImage.Format_ARGB32))),
                       x, y, w, h)


def erase(layer, rect, mask):
    """Take `mask` (bytes over `rect`) out of what the layer holds there: where the mask is full
    the layer is cleared, a graded mask fades it."""
    x, y, w, h = rect
    cut = QImage(w, h, QImage.Format_ARGB32)
    cut.fill(QColor(0, 0, 0))
    cut.setAlphaChannel(nodes.gray_image(bytes(mask), w, h))
    current = QImage(bytes(layer.pixelData(x, y, w, h)), w, h, w * 4, QImage.Format_ARGB32).copy()
    painter = QPainter(current)
    painter.setCompositionMode(QPainter.CompositionMode_DestinationOut)
    painter.drawImage(0, 0, cut)
    painter.end()
    layer.setPixelData(QByteArray(nodes.bgra_bytes(current.convertToFormat(QImage.Format_ARGB32))),
                       x, y, w, h)
