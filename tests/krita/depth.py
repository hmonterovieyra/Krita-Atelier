"""Headless check (run with scripts/krita-headless.sh): marks, result layers and their masks in
documents of 16 and 32 bits per channel (a camera NEF opens as 16-bit RGBA), not only 8."""
import json
import os
import traceback


def _mask(width, height, box):
    from PyQt5.QtGui import QColor, QImage
    image = QImage(width, height, QImage.Format_Grayscale8)
    image.fill(QColor(0, 0, 0))
    x0, y0, w, h = box
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            image.setPixelColor(x, y, QColor(255, 255, 255))
    return image


def _rgb(doc, x, y):
    from PyQt5.QtGui import QColor
    return list(QColor(doc.projection(x, y, 1, 1).pixel(0, 0)).getRgb()[:3])


def _depth(depth):
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations import mark
    from krita_atelier.workbench import nodes
    from krita_atelier.workbench.compose import add_refine_layer
    doc = Krita.instance().createDocument(100, 80, f"depth-{depth}", "RGBA", depth, "", 72.0)
    out = {"white": _rgb(doc, 5, 5)}
    node = mark.mark_from_masks(doc, "remove", [_mask(100, 80, (30, 20, 40, 40))])
    doc.refreshProjection()
    out["mark"] = {"inside": _rgb(doc, 50, 40), "outside": _rgb(doc, 5, 5),
                   "bbox": mark.mark_bbox(doc, "remove")}
    node.remove()
    red = QImage(100, 80, QImage.Format_ARGB32)
    red.fill(QColor(200, 30, 30))
    layer = nodes.add_paint_layer(doc, doc.rootNode(), "Result", red)
    doc.refreshProjection()
    out["layer"] = _rgb(doc, 5, 5)
    layer.remove()
    blue = QImage(100, 80, QImage.Format_ARGB32)
    blue.fill(QColor(30, 60, 200))
    add_refine_layer(doc, blue, _mask(100, 80, (30, 20, 40, 40)), name="Patch", mask_name="Area")
    doc.refreshProjection()
    out["refine"] = {"inside": _rgb(doc, 50, 40), "outside": _rgb(doc, 5, 5)}
    doc.close()
    return out


def __main__(args):
    result = {"ok": True}
    try:
        for depth in ("U8", "U16", "F32"):
            result[depth] = _depth(depth)
    except Exception:  # noqa: BLE001 - reported to the test
        result = {"ok": False, "error": traceback.format_exc()}
    with open(os.environ["ATELIER_RESULT"], "w") as f:
        json.dump(result, f)
