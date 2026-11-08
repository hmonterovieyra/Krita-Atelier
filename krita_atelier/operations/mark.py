"""The "Atelier mark" layer: the user paints over the target with Krita's brush and its painted
pixels become the mask for remove / replace / modify (a selection is the fallback).

The mark is only an input: operations hide it so it never reaches the image the engine sees,
and discard it after a successful job, so every new mark starts empty. A failed or cancelled
job keeps it painted for a retry. Hidden marks are not used as masks.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from contextlib import contextmanager

from krita import ManagedColor, Selection
from PyQt5.QtCore import QByteArray
from PyQt5.QtGui import QColor

from . import plan

MARK_LAYER = "Atelier mark"
MARK_OPACITY = 128  # about 50 %: the object stays visible under the paint
MARK_COLOR = (230, 30, 30)
BRUSH_TOOL = "KritaShape/KisToolBrush"
_BINARY = bytes([0] + [255] * 255)  # any painted alpha marks the pixel


def find_mark(doc):
    return next((n for n in doc.rootNode().childNodes()
                 if n.name() == MARK_LAYER and n.type() == "paintlayer"), None)


def ensure_mark(doc):
    """Create (or reuse and show) the mark layer at the top of the stack and make it active."""
    root = doc.rootNode()
    node = find_mark(doc)
    stack = [n for n in root.childNodes() if n.type() != "selectionmask"]
    if node is None:
        node = doc.createNode(MARK_LAYER, "paintlayer")
        root.addChildNode(node, stack[-1] if stack else None)
    elif stack[-1].uniqueId() != node.uniqueId():
        node.remove()
        root.addChildNode(node, [n for n in stack if n.uniqueId() != node.uniqueId()][-1])
    node.setOpacity(MARK_OPACITY)
    node.setVisible(True)
    doc.setActiveNode(node)
    doc.refreshProjection()
    return node


def clear_mark(doc):
    """Delete the mark layer; False when there is none."""
    node = find_mark(doc)
    if node is None:
        return False
    node.remove()
    doc.refreshProjection()
    return True


def mark_selection(doc):
    """Selection of the visible mark's painted pixels, or None when there is nothing painted."""
    node = find_mark(doc)
    if node is None or not node.visible():
        return None
    b = node.bounds()
    if b.width() <= 0 or b.height() <= 0:
        return None
    alpha = bytes(node.pixelData(b.x(), b.y(), b.width(), b.height()))[3::4].translate(_BINARY)
    if not alpha.strip(b"\x00"):
        return None
    sel = Selection()
    sel.setPixelData(QByteArray(alpha), b.x(), b.y(), b.width(), b.height())
    return sel


def mask_selection(doc):
    """The mask source for remove / replace / modify: the painted mark, else the active
    selection, else None."""
    sel = mark_selection(doc)
    if sel is not None:
        return sel
    sel = doc.selection()
    if sel is None or sel.width() <= 0 or sel.height() <= 0:
        return None
    return sel


@contextmanager
def hidden_mark(doc):
    """Hide a visible mark while the operation reads the projection. On success the mark has
    done its job and is discarded, so the next "Mark with brush" starts from an empty layer;
    if the operation fails or is cancelled it is shown again, still painted, to retry."""
    node = find_mark(doc)
    visible = node is not None and node.visible()
    if visible:
        node.setVisible(False)
    try:
        yield
    except BaseException:
        if visible:
            node.setVisible(True)
            doc.refreshProjection()
        raise
    if visible:
        node.remove()
        doc.refreshProjection()


def activate_brush(app, doc):
    """Switch Krita to the freehand brush with a visible color and a size that suits the
    document. Needs a window with a view (absent when Krita runs headless); returns what
    could be done: {"tool": bool, "view": bool}."""
    action = app.action(BRUSH_TOOL)
    if action is not None:
        action.trigger()
    window = app.activeWindow()
    view = window.activeView() if window is not None else None
    if view is not None:
        view.setForeGroundColor(ManagedColor.fromQColor(QColor(*MARK_COLOR), view.canvas()))
        view.setBrushSize(float(plan.mark_brush_size(doc.width(), doc.height())))
    return {"tool": action is not None, "view": view is not None}
