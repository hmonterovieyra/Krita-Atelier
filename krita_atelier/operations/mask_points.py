"""Points for SAM 3.1 in the mask panel: the user paints green dots on what to take in and red
dots on what to leave out, on a points layer on top; Find from points asks SAM what they touch
and the panel adds it to the chosen mask as one more piece.

Checked on a real photo with ComfyUI's SAM3_Detect: one point on a beanie took it whole, a point
on the face kept the face out. Requires Krita and PyQt5; import only from code running inside
Krita.
"""
from ..vision import segment
from ..workbench import mask_points as mpt
from ..workbench import nodes
from . import _krita, mark

LAYER = "Atelier points"  # sources.POINTS_LAYER: never one of the document's images
OWN_LAYERS = "Atelier"  # the plugin's marks, masks and previews: never shown to SAM
LABEL = "picked"  # the piece's label (concept.picked, clutter.picked)


class NoPoints(ValueError):
    ui_key = "points_none"


def find_layer(doc):
    return next((n for n in doc.rootNode().childNodes() if n.name() == LAYER), None)


def ensure_layer(doc):
    """The points layer on top of the stack, shown and active."""
    root = doc.rootNode()
    node = find_layer(doc)
    stack = [n for n in root.childNodes() if n.type() != "selectionmask"]
    if node is None:
        node = nodes.new_paint_layer(doc, LAYER)
        root.addChildNode(node, stack[-1] if stack else None)
    elif stack and stack[-1].uniqueId() != node.uniqueId():
        node.remove()
        others = [n for n in stack if n.uniqueId() != node.uniqueId()]
        root.addChildNode(node, others[-1] if others else None)
    node.setVisible(True)
    doc.setActiveNode(node)
    doc.refreshProjection()
    return node


def activate(app, doc, positive=True):
    """The points layer active and the brush in the colour of a point to take in (`positive`)
    or to leave out."""
    ensure_layer(doc)
    return mark.activate_colour(app, doc, mpt.POSITIVE if positive else mpt.NEGATIVE)


def read(doc):
    """([(x, y)] to take in, [(x, y)] to leave out) painted on the points layer."""
    node = find_layer(doc)
    if node is None:
        return [], []
    width, height = doc.width(), doc.height()
    return mpt.dots(bytes(node.pixelData(0, 0, width, height)), width, height)


def discard(doc):
    node = find_layer(doc)
    if node is not None:
        node.remove()
        doc.refreshProjection()


def _canvas(doc):
    """The photo without the plugin's own layers (marks, masks, previews, the points)."""
    shown = [n for n in doc.rootNode().childNodes()
             if n.visible() and n.name().startswith(OWN_LAYERS)]
    for node in shown:
        node.setVisible(False)
    try:
        if shown:
            doc.refreshProjection()
        return _krita.projection(doc)
    finally:
        for node in shown:
            node.setVisible(True)
        if shown:
            doc.refreshProjection()


def find(doc, engine=None, settings=None, on_progress=None):
    """What the painted points touch, as a SegmentedObject at document size, or None (the
    points stay for another try). Found, the points layer is removed."""
    positive, negative = read(doc)
    if not positive:
        raise NoPoints("paint at least one point to take in")
    found = segment.find_at_points(doc, positive, negative, engine=engine, settings=settings,
                                   on_progress=on_progress, canvas=_canvas(doc))
    if found is not None:
        discard(doc)
    return found


def piece_in(found, rect):
    """The part of `found` inside a mask's `rect` as a mask_layers.Piece, or None."""
    from . import mask_layers
    x, y, w, h = rect
    bx, by, bw, bh = found.bbox
    left, top = max(bx, x), max(by, y)
    right, bottom = min(bx + bw, x + w), min(by + bh, y + h)
    if right <= left or bottom <= top:
        return None
    return mask_layers.piece_of(LABEL, found.mask.copy(x, y, w, h),
                                (left - x, top - y, right - left, bottom - top), rect)
