"""Headless check: Follow the photo puts BiRefNet's matte on the edge of a mask layer. The photo's
object (white) starts at row 590; the mask starts at row 600. A fake engine answers the matte from
the uploaded crop (white is the object), so the mask's edge moves to the photo's."""
import json
import os
import traceback

W, H = 1000, 1000
TOP_PHOTO, TOP_MASK = 590, 600
LEFT, RIGHT = 200, 800


class MatteEngine:
    def __init__(self, has=True):
        self.has, self.uploads, self.graphs, self.crop = has, [], [], None

    def has_node(self, node):
        return self.has and node == "AtelierBiRefNet"

    def upload(self, path, name=None):
        from PyQt5.QtGui import QImage
        self.crop = QImage(path)
        self.uploads.append((self.crop.width(), self.crop.height()))
        self.red_seen = any(self.crop.pixelColor(x, y).name() == "#ff0000"  # the mask's colour
                            for y in range(0, self.crop.height(), 5)
                            for x in range(0, self.crop.width(), 5))
        return name or path

    def run_nodes(self, graph, timeout=600):
        from krita_atelier.comfyui.client import NodeResults
        self.graphs.append(sorted({n["class_type"] for n in graph.values()}))
        save = next(nid for nid, n in graph.items() if n["class_type"] == "SaveImage")
        return NodeResults({save: [{"filename": "matte"}]})

    def download(self, image):
        from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
        from PyQt5.QtGui import QColor, QImage
        crop = self.crop
        out = QImage(crop.width(), crop.height(), QImage.Format_RGB32)
        for y in range(crop.height()):
            for x in range(crop.width()):
                value = 255 if crop.pixelColor(x, y).green() > 200 else 0  # white, not red
                out.setPixelColor(x, y, QColor(value, value, value))
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        out.save(buffer, "PNG")
        return bytes(data)


def build():
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage, QPainter
    from krita_atelier.operations import mask_layers
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(W, H, "follow", "RGBA", "U8", "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    photo = QImage(W, H, QImage.Format_ARGB32)
    photo.fill(QColor(100, 100, 100))
    painter = QPainter(photo)
    painter.fillRect(LEFT, TOP_PHOTO, RIGHT - LEFT, H - TOP_PHOTO, QColor(240, 240, 240))
    painter.end()
    nodes.add_paint_layer(doc, doc.rootNode(), "Photo", photo)
    layer = nodes.add_paint_layer(doc, doc.rootNode(), "Mask", QImage(W, H, QImage.Format_ARGB32))
    rect = (0, 0, W, H)
    base = bytearray(W * H)
    for y in range(TOP_MASK, H):
        base[y * W + LEFT:y * W + RIGHT] = b"\xff" * (RIGHT - LEFT)
    base = bytes(base)
    mask_layers.write(layer, rect, base, (255, 0, 0))  # shown, as the mask panel shows it
    engine = MatteEngine()
    mask = mask_layers.follow_photo(doc, layer, rect, base, (255, 0, 0), engine=engine)
    stored = mask_layers.alpha(layer, rect)
    at = lambda m, x, y: m[y * W + x]  # noqa: E731
    out = {"ok": True, "returned_is_stored": mask == stored,
           "column": {str(y): at(stored, 500, y) for y in (580, 595, 650)},
           "outside": at(stored, 100, 800), "colour": list(bytes(layer.pixelData(500, 800, 1, 1))[:3]),
           "graphs": engine.graphs, "uploads": engine.uploads, "red_seen": engine.red_seen,
           "mask_visible_after": layer.visible()}
    missing = MatteEngine(has=False)
    try:
        mask_layers.follow_photo(doc, layer, rect, base, (255, 0, 0), engine=missing)
        out["missing"] = None
    except Exception as exc:  # noqa: BLE001 - the message is the observed effect
        out["missing"] = f"{type(exc).__name__}: {exc}"
    out["missing_uploads"] = len(missing.uploads)
    try:
        mask_layers.follow_photo(doc, layer, rect, bytes(W * H), (255, 0, 0), engine=engine)
        out["empty"] = None
    except Exception as exc:  # noqa: BLE001
        out["empty"] = f"{type(exc).__name__}: {exc}"
    doc.close()
    return out


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build()
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f, default=str)
