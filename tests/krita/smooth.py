"""Headless check (run with scripts/krita-headless.sh): Smooth artifacts finds lines on a smooth
sky (not on texture), fills them from around on a "Smoothed" layer and consumes its mark."""
import json
import os
import random
import traceback

W, H = 300, 200
LINE_YS = (40, 70)  # two dark lines across the sky
SKY_ROWS = 110  # rows 0..109 are a smooth gradient, the rest is a noisy texture


def _sky(y):
    return (150 + y // 4, 190 + y // 8, 250)


def _picture():
    from PyQt5.QtGui import QColor, QImage
    rng = random.Random(5)
    image = QImage(W, H, QImage.Format_ARGB32)
    for y in range(H):
        for x in range(W):
            if y < SKY_ROWS:
                colour = (30, 30, 35) if any(abs(y - ly) <= 1 for ly in LINE_YS) else _sky(y)
            else:
                v = rng.randint(40, 200)
                colour = (v, v // 2 + 40, 60)
            image.setPixelColor(x, y, QColor(*colour))
    return image


def _rgb(doc, x, y):
    from PyQt5.QtGui import QColor
    doc.refreshProjection()
    doc.waitForDone()
    return list(QColor(doc.projection(x, y, 1, 1).pixel(0, 0)).getRgb()[:3])


def _marked(doc, x, y):
    from krita_atelier.operations import mark
    node = mark.find_mark(doc, "smooth")
    return node is not None and bytes(node.pixelData(x, y, 1, 1))[3] > 0


def build():
    from krita import Krita, Selection
    from krita_atelier.operations import mark, smooth
    from krita_atelier.workbench import nodes
    out = {}
    doc = Krita.instance().createDocument(W, H, "smooth-it", "RGBA", "U8", "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    nodes.add_paint_layer(doc, doc.rootNode(), "Photo", _picture())
    out["before"] = {"line": _rgb(doc, 150, 40), "sky": _rgb(doc, 150, 55)}
    # inside a selection that leaves the right half out
    half = Selection()
    half.select(0, 0, W // 2, H, 255)
    out["half_share"] = smooth.find(doc, half)
    out["half_marks"] = {"left_line": _marked(doc, 60, 40), "right_line": _marked(doc, 250, 40)}
    mark.discard_mark(doc, "smooth")
    out["share"] = smooth.find(doc)
    out["marks"] = {"line": _marked(doc, 150, 40), "line2": _marked(doc, 220, 70),
                    "sky": _marked(doc, 150, 55), "texture": sum(
                        _marked(doc, x, y) for x in range(5, W, 10) for y in range(120, H, 10))}
    result = smooth.smooth(doc, mark.mask_selection(doc, "smooth"))
    out["layers"] = [n.name() for n in doc.rootNode().childNodes()
                     if n.type() != "selectionmask"]
    out["layer_mask"] = [c.name() for c in result.layer.childNodes()]
    out["after"] = {"line": _rgb(doc, 150, 40), "line2": _rgb(doc, 220, 70),
                    "texture": _rgb(doc, 150, 150)}
    out["expected"] = {"line": list(_sky(40)), "line2": list(_sky(70))}
    out["texture_before"] = _rgb(doc, 150, 150)
    out["mark_left"] = mark.find_mark(doc, "smooth") is not None
    out["recipe"] = {"operation": result.recipe.operation, "params": result.recipe.params,
                     "model": result.recipe.checkpoint}
    try:
        smooth.smooth(doc, None)
    except ValueError as exc:
        out["no_area"] = str(exc)
    doc.close()
    return out


def __main__(args):
    try:
        result = {"ok": True, **build()}
    except Exception:  # noqa: BLE001 - reported to the test
        result = {"ok": False, "error": traceback.format_exc()}
    with open(os.environ["ATELIER_RESULT"], "w") as f:
        json.dump(result, f)
