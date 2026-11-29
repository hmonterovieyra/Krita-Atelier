"""Headless check (run with scripts/krita-headless.sh): the selective colour layers (black and
white, sepia and per-object colour) on a document with user layers, including the rendered
projection so the effect itself is checked, not only the node properties."""
import json
import os
import traceback

from operations_fake import new_document, pixel, snapshot, tree


def object_mask(width, height, rects):
    from PyQt5.QtGui import QColor, QImage
    image = QImage(width, height, QImage.Format_Grayscale8)
    image.fill(QColor(0, 0, 0))
    for x, y, w, h in rects:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                image.setPixelColor(xx, yy, QColor(255, 255, 255))
    return image


def named(doc, name):
    from krita_atelier.operations import selective_color
    return next((node for node in doc.rootNode().childNodes()
                 if node.name() == selective_color.LAYERS[0 if name == "gray" else 1]), None)


def describe(doc):
    from krita_atelier.operations import selective_color
    out = {}
    for key, name in (("gray", selective_color.DESATURATE), ("tint", selective_color.SEPIA_TINT)):
        layer = next((node for node in doc.rootNode().childNodes() if node.name() == name), None)
        if layer is None:
            continue
        mask = next((child for child in layer.childNodes() if child.type() == "transparencymask"), None)
        out[key] = {"blend": layer.blendingMode(), "opacity": layer.opacity(),
                    "pixel": pixel(layer, 10, 10),
                    "mask": None if mask is None else {
                        "inside": bytes(mask.pixelData(15, 15, 1, 1))[0],
                        "outside": bytes(mask.pixelData(100, 60, 1, 1))[0]}}
    return out


def projection_pixel(doc, x, y):
    from PyQt5.QtGui import QImage
    doc.refreshProjection()
    doc.waitForDone()
    color = doc.projection(0, 0, doc.width(), doc.height()).convertToFormat(
        QImage.Format_ARGB32).pixelColor(x, y)
    return [color.red(), color.green(), color.blue()]


def build(out_dir):
    from krita_atelier.operations import selective_color

    res = {"ok": True}
    doc = new_document("colour-it", 120, 80)
    before = snapshot(doc)
    res["base_pixel"] = projection_pixel(doc, 100, 60)
    res["full"] = {"layers": selective_color.apply_color(doc, "full"),
                   "top_level": [n.name() for n in doc.rootNode().childNodes()]}

    selective_color.apply_color(doc, "bw")
    res["bw"] = {"described": describe(doc),
                 "top_level": [n.name() for n in doc.rootNode().childNodes()],
                 "rendered": projection_pixel(doc, 100, 60),
                 "unchanged": all(snapshot(doc).get(k) == v for k, v in before.items())}

    selective_color.apply_color(doc, "sepia")
    res["sepia"] = {"described": describe(doc), "rendered": projection_pixel(doc, 100, 60),
                    "desaturates": sum(1 for n in doc.rootNode().childNodes()
                                       if n.name() == selective_color.DESATURATE),
                    "tints": sum(1 for n in doc.rootNode().childNodes()
                                 if n.name() == selective_color.SEPIA_TINT)}

    mask = object_mask(120, 80, [(10, 10, 20, 10)])
    selective_color.apply_color(doc, "per_object", masks=[mask])
    res["per_object"] = {**describe(doc), "inside": projection_pixel(doc, 15, 15),
                         "outside": projection_pixel(doc, 100, 60)}
    selective_color.apply_color(doc, "per_object", masks=[mask], keep_in_colour=False)
    res["per_object_only"] = {**describe(doc), "inside": projection_pixel(doc, 15, 15),
                              "outside": projection_pixel(doc, 100, 60)}
    res["errors"] = {"no_masks": _error(lambda: selective_color.apply_color(doc, "per_object")),
                     "bad_mode": _error(lambda: selective_color.apply_color(doc, "neon"))}

    res["cleared"] = [selective_color.clear_colour(doc),
                      selective_color.clear_colour(doc)]
    res["top_level_after"] = [n.name() for n in doc.rootNode().childNodes()]
    res["tree"] = tree(doc.rootNode())
    doc.close()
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
