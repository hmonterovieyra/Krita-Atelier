"""Headless check (run with scripts/krita-headless.sh): Sharpen's three methods on a picture with
one vertical edge between a dark and a light half, and the frequency separation."""
import json
import os
import traceback

W, H = 120, 80


def _doc(name):
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(W, H, name, "RGBA", "U8", "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    image = QImage(W, H, QImage.Format_ARGB32)
    for y in range(H):
        for x in range(W):
            v = 60 if x < 60 else 180
            image.setPixelColor(x, y, QColor(v, v, v))
    nodes.add_paint_layer(doc, doc.rootNode(), "Photo", image)
    return doc


def _grey(doc, x, y):
    from PyQt5.QtGui import QColor
    doc.waitForDone()  # as the canvas shows it: no forced refresh
    return QColor(doc.projection(x, y, 1, 1).pixel(0, 0)).red()


def _top(doc):
    return [n.name() for n in doc.rootNode().childNodes() if n.type() != "selectionmask"]


def build():
    from krita_atelier.imaging.sharpen import Sharpen
    from krita_atelier.operations import sharpen
    out = {}
    for method in ("high_pass", "unsharp", "edges"):
        doc = _doc(method)
        before = [_grey(doc, x, 40) for x in (10, 58, 62, 110)]
        shown = sharpen.apply(doc, Sharpen(method, 100, 4, 0))
        group = next(n for n in doc.rootNode().childNodes() if n.name() == sharpen.GROUP)
        layer = group.childNodes()[0]
        first = str(layer.uniqueId())
        after = [_grey(doc, x, 40) for x in (10, 58, 62, 110)]
        sharpen.apply(doc, Sharpen(method, 40, 4, 0))  # the amount alone: the same layer
        same = str(group.childNodes()[0].uniqueId()) == first
        out[method] = {"shown": shown, "top": _top(doc), "before": before, "after": after,
                       "blend": layer.blendingMode(), "type": layer.type(), "same_layer": same,
                       "opacity_after": group.childNodes()[0].opacity()}
        out[method]["removed"] = [sharpen.remove(doc), sharpen.remove(doc), _top(doc)]
        doc.close()
    doc = _doc("separate")
    before = [_grey(doc, x, 40) for x in (10, 55, 58, 62, 65, 110)]
    group = sharpen.separate(doc, 6)
    out["separate"] = {"name": group.name(), "children": [c.name() for c in group.childNodes()],
                       "blends": [c.blendingMode() for c in group.childNodes()],
                       "before": before,
                       "after": [_grey(doc, x, 40) for x in (10, 55, 58, 62, 65, 110)],
                       "low_edge": [_grey_of(group.childNodes()[0], x) for x in (58, 62)]}
    doc.close()
    return out


def _grey_of(node, x):
    return bytes(node.pixelData(x, 40, 1, 1))[2]


def __main__(args):
    try:
        result = {"ok": True, **build()}
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(os.environ["ATELIER_RESULT"], "w") as f:
        json.dump(result, f)
