"""The Detect tab's preview: what the user picked in the list, coloured on the canvas.

One locked "Atelier preview" layer on top, magenta (no mark uses it) at about half opacity, holds
the union of the picked items and is replaced on every change. It is only a view: it is not a
mark, the panel removes it before any job, and the detection and the final export hide it.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from contextlib import contextmanager

from ..workbench import nodes
from . import mark

PREVIEW_LAYER = mark.PREVIEW_LAYER
PREVIEW_COLOR = (230, 0, 230)
PREVIEW_OPACITY = 150


def find(doc):
    return next((n for n in doc.rootNode().childNodes() if n.name() == PREVIEW_LAYER), None)


def show(doc, masks):
    """Colour the union of `masks` on top of the canvas (an empty list clears it); returns the
    layer, or None when nothing is shown. The active layer stays the user's."""
    if not masks:
        clear(doc)
        return None
    node = find(doc)
    root = doc.rootNode()
    stack = [n for n in root.childNodes() if n.type() != "selectionmask"]
    if node is None:
        node = nodes.new_paint_layer(doc, PREVIEW_LAYER)
        root.addChildNode(node, stack[-1] if stack else None)
    elif stack and stack[-1].uniqueId() != node.uniqueId():
        node.remove()
        others = [n for n in stack if n.uniqueId() != node.uniqueId()]
        root.addChildNode(node, others[-1] if others else None)
    node.setLocked(False)
    mark.paint_union(doc, node, masks, PREVIEW_COLOR, add=False)
    node.setOpacity(PREVIEW_OPACITY)
    node.setVisible(True)
    node.setLocked(True)
    doc.refreshProjection()
    return node


def clear(doc):
    """Remove the preview; False when there was none."""
    node = find(doc)
    if node is None:
        return False
    node.setLocked(False)
    node.remove()
    doc.refreshProjection()
    return True


@contextmanager
def hidden(doc):
    """Hide the preview while the canvas is read (it must never reach an engine or a file)."""
    node = find(doc)
    visible = node is not None and node.visible()
    if visible:
        node.setVisible(False)
        doc.refreshProjection()
    try:
        yield
    finally:
        if visible:
            node.setVisible(True)
            doc.refreshProjection()
