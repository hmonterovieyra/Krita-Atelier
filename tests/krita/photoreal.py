"""Headless check (run with scripts/krita-headless.sh): Back to photo with a stand-in ComfyUI
(SDXL) and a stand-in Klein: what is asked, the "Back to photo" layer and its zone mask."""
import json
import os
import traceback

W, H = 120, 80


class PhotoEngine:
    """Answers any graph with a flat green picture; keeps the graphs it ran."""

    def __init__(self):
        self.graphs, self.uploads = [], []

    def upload(self, path, name=None):
        self.uploads.append(name or path)
        return name or path

    def run(self, graph, timeout=600, progress=None):
        self.graphs.append(graph)
        return [{"filename": "photo.png"}]

    def download(self, image):
        from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
        from PyQt5.QtGui import QColor, QImage
        out = QImage(W, H, QImage.Format_RGB32)
        out.fill(QColor(30, 200, 40))
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        out.save(buffer, "PNG")
        return bytes(data)


def _doc():
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(W, H, "photo", "RGBA", "U8", "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    image = QImage(W, H, QImage.Format_ARGB32)
    image.fill(QColor(200, 60, 60))
    nodes.add_paint_layer(doc, doc.rootNode(), "Picture", image)
    return doc


def _left_zone():
    from PyQt5.QtGui import QColor, QImage
    zone = QImage(W, H, QImage.Format_Grayscale8)
    zone.fill(QColor(0, 0, 0))
    for y in range(H):
        for x in range(W // 2):
            zone.setPixelColor(x, y, QColor(255, 255, 255))
    return zone


def _pixel(doc, x, y):
    doc.refreshProjection()
    doc.waitForDone()
    return list(doc.projection(x, y, 1, 1).pixelColor(0, 0).getRgb()[:3])


def _layers(doc):
    out = {}
    for node in doc.rootNode().childNodes():
        masks = [c.name() for c in node.childNodes() if c.type() == "transparencymask"]
        out[node.name()] = {"opacity": node.opacity(), "masks": masks}
    return out


def build():
    from krita_atelier.operations import jobs, photoreal
    settings = jobs.OperationSettings(save_recipes=False)
    res = {"ok": True}
    doc = _doc()
    engine = PhotoEngine()
    events = []
    result = photoreal.to_photo(doc, strength=0.5, zone=_left_zone(), description="a red wall",
                                fidelity=0.6, seed=7, engine=engine, settings=settings,
                                on_progress=lambda e: events.append(e.stage))
    graph = engine.graphs[-1]
    kinds = sorted({n["class_type"] for n in graph.values()})
    texts = [n["inputs"]["text"] for n in graph.values() if n["class_type"] == "CLIPTextEncode"]
    denoise = [n["inputs"]["denoise"] for n in graph.values() if "denoise" in n.get("inputs", {})]
    res["sdxl"] = {"layers": _layers(doc), "inside": _pixel(doc, 20, 40),
                   "outside": _pixel(doc, 100, 40), "texts": texts, "denoise": denoise,
                   "controlnet": any("ControlNet" in k for k in kinds),
                   "stages": sorted(set(events)), "layer": result.layer.name(),
                   "recipe": {k: result.recipe.params.get(k)
                              for k in ("strength", "denoise", "fidelity", "zone")},
                   "operation": result.recipe.operation}
    doc.close()

    doc = _doc()

    class Klein:
        def __init__(self):
            self.calls = []

        def edit(self, doc, instruction, **common):
            from krita_atelier.operations import _krita
            from PyQt5.QtGui import QColor, QImage
            self.calls.append({"instruction": instruction, "common": sorted(common),
                               "strength": common.get("strength")})
            image = QImage(W, H, QImage.Format_ARGB32)
            image.fill(QColor(30, 200, 40))
            return jobs.OperationResult(layer=_krita.add_top_layer(doc, "Edited", image),
                                        recipe={}, recipe_path=None, warnings=[])

    klein = Klein()
    result = photoreal.to_photo_klein(doc, klein, strength=0.8, zone=None, description="",
                                      seed=3)
    res["klein"] = {"layers": _layers(doc), "call": klein.calls[-1],
                    "layer": result.layer.name()}
    try:
        photoreal.to_photo(doc, strength=0.5, zone=_left_zone().scaled(10, 10), engine=engine,
                           settings=settings)
        res["bad_zone"] = None
    except ValueError as exc:
        res["bad_zone"] = str(exc)
    doc.close()
    return res


def __main__(args):
    try:
        result = build()
    except Exception:  # noqa: BLE001 - reported to the test
        result = {"ok": False, "error": traceback.format_exc()}
    with open(os.environ["ATELIER_RESULT"], "w") as f:
        json.dump(result, f)
