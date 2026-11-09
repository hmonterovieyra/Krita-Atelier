"""Headless check (run with scripts/krita-headless.sh): the finishing layers (tone, focus, depth
of field, vignette, grain), including rendered pixels and the transparency masks that limit them."""
import json
import os
import traceback

from operations_fake import new_document, pixel, snapshot, tree


def checker_document():
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(120, 80, "checker", "RGBA", "U8", "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    image = QImage(120, 80, QImage.Format_ARGB32)
    for y in range(80):
        for x in range(120):
            value = 255 if ((x // 10 + y // 10) % 2 == 0) else 0
            image.setPixelColor(x, y, QColor(value, value, value))
    nodes.add_paint_layer(doc, doc.rootNode(), "Background", image)
    return doc


def half_mask(width, height, left=True):
    from PyQt5.QtGui import QColor, QImage
    image = QImage(width, height, QImage.Format_Grayscale8)
    image.fill(QColor(0, 0, 0))
    start, end = (0, width // 2) if left else (width // 2, width)
    for y in range(height):
        for x in range(start, end):
            image.setPixelColor(x, y, QColor(255, 255, 255))
    return image


def projection_pixel(doc, x, y):
    from PyQt5.QtGui import QImage
    doc.refreshProjection()
    doc.waitForDone()
    color = doc.projection(0, 0, doc.width(), doc.height()).convertToFormat(
        QImage.Format_ARGB32).pixelColor(x, y)
    return [color.red(), color.green(), color.blue()]


def layer(doc, name):
    return next((node for node in doc.rootNode().childNodes() if node.name() == name), None)


def describe(doc):
    from krita_atelier.operations import finishing
    out = {}
    for name in finishing.NAMES:
        node = layer(doc, name)
        if node is None:
            continue
        mask = next((child for child in node.childNodes() if child.type() == "transparencymask"), None)
        out[name] = {"type": node.type(), "blend": node.blendingMode(), "opacity": node.opacity(),
                     "mask": None if mask is None else {
                         "left": bytes(mask.pixelData(15, 15, 1, 1))[0],
                         "right": bytes(mask.pixelData(100, 15, 1, 1))[0],
                         "corner": bytes(mask.pixelData(2, 2, 1, 1))[0],
                         "center": bytes(mask.pixelData(58, 34, 1, 1))[0]}}
    return out


def build(out_dir):
    from krita_atelier.operations import finishing

    res = {"ok": True}

    flat = new_document("flat", 120, 80)
    before = snapshot(flat)
    stripe = projection_pixel(flat, 20, 40)
    finishing.apply_finishing(flat, finishing.Finishing(tone=True))
    res["tone"] = {"layers": describe(flat), "before": stripe,
                   "after": projection_pixel(flat, 20, 40),
                   "unchanged": all(snapshot(flat).get(k) == v for k, v in before.items())}

    finishing.apply_finishing(flat, finishing.Finishing(vignette=True))
    res["vignette"] = {"layers": describe(flat), "corner": projection_pixel(flat, 2, 2),
                       "center": projection_pixel(flat, 58, 34)}
    res["vignette"]["corner_before"] = [200, 180, 150]

    finishing.Finishing()
    finishing.apply_finishing(flat, finishing.Finishing(grain=True))
    points = [(20, 10), (40, 20), (80, 60), (100, 70), (60, 12)]
    res["grain"] = {"layers": describe(flat),
                    "samples": [[list(point), projection_pixel(flat, *point)] for point in points],
                    "before": [200, 180, 150]}
    res["errors"] = {"focus_without_mask": _error(lambda: finishing.apply_finishing(
        flat, finishing.Finishing(focus=True))),
        "dof_without_mask": _error(lambda: finishing.apply_finishing(
            flat, finishing.Finishing(depth_of_field=True))),
        "bad_mask": _error(lambda: finishing.apply_finishing(
            flat, finishing.Finishing(focus=True), subject_mask=half_mask(20, 20)))}

    checker = checker_document()
    subject = half_mask(120, 80, left=True)
    res["checker_before"] = {"left": projection_pixel(checker, 15, 15),
                             "right": projection_pixel(checker, 95, 15)}
    finishing.apply_finishing(checker, finishing.Finishing(focus=True, depth_of_field=True),
                              subject_mask=subject)
    res["checker"] = {"layers": describe(checker),
                      "left": projection_pixel(checker, 15, 15),
                      "right": projection_pixel(checker, 95, 15),
                      "order": [n.name() for n in checker.rootNode().childNodes()]}
    checker.close()

    finishing.apply_finishing(flat, finishing.Finishing(focus=True, depth_of_field=True, tone=True,
                                                        grain=True, vignette=True),
                              subject_mask=half_mask(120, 80))
    res["all"] = {"order": [n.name() for n in flat.rootNode().childNodes()],
                  "count": len(describe(flat))}
    res["cleared"] = [finishing.clear_finishing(flat), finishing.clear_finishing(flat)]
    res["top_level_after"] = [n.name() for n in flat.rootNode().childNodes()]
    res["tree"] = tree(flat.rootNode())
    flat.close()
    return res


def _error(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - the error is the observed effect
        return f"{type(exc).__name__}: {exc}"
    return None


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f, default=str)
