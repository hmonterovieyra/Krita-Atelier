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


def edge_energy(doc, x0, x1):
    """Mean step between horizontal neighbours of the projection's red channel, columns x0..x1."""
    image = doc.projection(0, 0, doc.width(), doc.height())
    steps = [abs(image.pixelColor(x, y).red() - image.pixelColor(x + 1, y).red())
             for y in range(doc.height()) for x in range(x0, x1 - 1)]
    return round(sum(steps) / len(steps), 3)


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


class DepthEngine:
    """Answers the depth graph like ComfyUI with DA3: the left half (the subject) at depth 200,
    the right half's top band at 100 (far) with the sky in its top-right corner (depth 220: DA3
    puts a clear sky near), its bottom band at 190 (near the subject's depth)."""

    def __init__(self):
        self.graphs, self.uploads = [], []

    def upload(self, path, name=None):
        self.uploads.append(name or path)
        return name or path

    def run_nodes(self, graph, timeout=600):
        from krita_atelier.comfyui.client import NodeResults
        self.graphs.append(sorted({n["class_type"] for n in graph.values()}))
        saves = {n["inputs"]["filename_prefix"]: nid for nid, n in graph.items()
                 if n["class_type"] == "SaveImage"}
        return NodeResults({nid: [{"filename": prefix}] for prefix, nid in saves.items()})

    def download(self, image):
        from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
        from PyQt5.QtGui import QColor, QImage
        sky = image["filename"].endswith("_sky")
        out = QImage(120, 80, QImage.Format_RGB32)
        for y in range(80):
            for x in range(120):
                if sky:
                    value = 255 if (x >= 110 and y < 10) else 0
                elif x < 60:
                    value = 200
                elif x >= 110 and y < 10:
                    value = 220
                else:
                    value = 100 if y < 40 else 190
                out.setPixelColor(x, y, QColor(value, value, value))
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        out.save(buffer, "PNG")
        return bytes(data)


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
    strong = finishing.Finishing(tone=True, vignette=True, grain=True,
                                 strength={"tone": 200, "vignette": 200, "grain": 50})
    finishing.apply_finishing(flat, strong)
    res["strength"] = {"layers": describe(flat)}
    finishing.apply_finishing(flat, finishing.Finishing(tone=True, strength={"tone": 200}))
    res["strength"]["tone_after"] = projection_pixel(flat, 20, 40)  # tone alone: no vignette
    finishing.apply_finishing(flat, finishing.Finishing(tone=True))
    res["strength"]["tone_at_100"] = projection_pixel(flat, 20, 40)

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

    soft = checker_document()  # a soft picture: the checker, blurred, so it can get sharper
    from krita_atelier.workbench import nodes as _nodes
    _nodes.apply_filter(soft, soft.rootNode().childNodes()[0], "gaussian blur",
                        {"horizRadius": 3, "vertRadius": 3, "lockAspect": True})
    soft.refreshProjection()
    soft.waitForDone()
    inside, outside = (0, 56), (64, 120)  # the halves, away from the mask's edge at x = 60
    sharp = {"before": {"inside": edge_energy(soft, *inside), "outside": edge_energy(soft, *outside)}}
    for strength in (100, 200):
        finishing.apply_finishing(soft, finishing.Finishing(focus=True, strength={"focus": strength}),
                                  subject_mask=subject)
        soft.waitForDone()
        sharp[f"focus_{strength}"] = {"inside": edge_energy(soft, *inside),
                                      "outside": edge_energy(soft, *outside)}
    sharp["layers"] = [n.name() for n in soft.topLevelNodes() if n.name() != "Background"]
    res["sharpness"] = sharp
    soft.close()

    depth_doc = checker_document()
    engine = DepthEngine()
    area = finishing.depth_area(depth_doc, subject, engine=engine)
    at = lambda x, y: area[y * 120 + x]  # noqa: E731
    finishing.apply_finishing(depth_doc, finishing.Finishing(depth_of_field=True),
                              subject_mask=subject, depth_area=area)
    dof = next(c for c in finishing_layer(depth_doc).childNodes() if c.type() == "transparencymask")
    mask_at = lambda x, y: bytes(dof.pixelData(x, y, 1, 1))[0]  # noqa: E731
    res["depth"] = {"subject": at(15, 15), "far": at(100, 15), "near": at(100, 60),
                    "sky": at(115, 5), "mask": [mask_at(15, 15), mask_at(100, 15), mask_at(100, 60)],
                    "graphs": engine.graphs, "uploads": len(engine.uploads),
                    "bad_mask": _error(lambda: finishing.depth_area(depth_doc, half_mask(20, 20),
                                                                    engine=engine))}
    depth_doc.close()

    stages = []
    finishing.apply_finishing(flat, finishing.Finishing(focus=True, depth_of_field=True, tone=True,
                                                        grain=True, vignette=True),
                              subject_mask=half_mask(120, 80),
                              on_progress=lambda e: stages.append([e.stage, e.index, e.count]))
    res["stages"] = stages
    res["all"] = {"order": [n.name() for n in flat.rootNode().childNodes()],
                  "count": len(describe(flat))}
    res["cleared"] = [finishing.clear_finishing(flat), finishing.clear_finishing(flat)]
    res["top_level_after"] = [n.name() for n in flat.rootNode().childNodes()]
    res["tree"] = tree(flat.rootNode())
    flat.close()
    return res


def finishing_layer(doc):
    from krita_atelier.operations import finishing
    return layer(doc, finishing.DEPTH_OF_FIELD)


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
