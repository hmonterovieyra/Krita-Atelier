"""Headless check (run with scripts/krita-headless.sh): Reduce noise with Krita's wavelet reducer
(live) and with the AI model through the fake engine."""
import json
import os
import random
import traceback

W, H = 120, 80


def _doc(name):
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(W, H, name, "RGBA", "U8", "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    rng = random.Random(3)
    image = QImage(W, H, QImage.Format_ARGB32)
    for y in range(H):
        for x in range(W):
            v = max(0, min(255, int(128 + rng.gauss(0, 25))))
            image.setPixelColor(x, y, QColor(v, v, v))
    nodes.add_paint_layer(doc, doc.rootNode(), "Photo", image)
    return doc


def _spread(doc):
    """How far the middle row's greys spread from their mean: the noise."""
    doc.waitForDone()  # as the canvas shows it: no forced refresh
    # Keep the QImage alive while its bits are read: a temporary is freed as soon as
    # constBits() returns, and asstring() then reads whatever reused that memory.
    image = doc.projection(10, 40, 100, 1)
    row = bytes(image.constBits().asstring(image.byteCount()))[1::4]
    mean = sum(row) / len(row)
    return round((sum((v - mean) ** 2 for v in row) / len(row)) ** 0.5, 1)


def build():
    from operations_fake import FakeEngine, capture
    from krita_atelier.imaging.denoise import AI_MODEL, Denoise
    from krita_atelier.operations import denoise, jobs
    out = {}
    doc = _doc("wavelet")
    out["noisy"] = _spread(doc)
    shown = denoise.apply(doc, Denoise("wavelet", 80))
    group = next(n for n in doc.rootNode().childNodes() if n.name() == denoise.GROUP)
    first = str(group.childNodes()[0].uniqueId())
    out["wavelet"] = {"shown": shown, "spread": _spread(doc), "type": group.childNodes()[0].type()}
    denoise.apply(doc, Denoise("wavelet", 20))
    out["wavelet"]["weaker"] = _spread(doc)
    out["wavelet"]["same_layer"] = str(group.childNodes()[0].uniqueId()) == first
    out["ai_first"] = capture(lambda: denoise.apply(doc, Denoise("ai", 50)))
    out["removed"] = [denoise.remove(doc), denoise.remove(doc),
                      [n.name() for n in doc.rootNode().childNodes()]]
    engine = FakeEngine()
    out["missing"] = capture(lambda: denoise.apply_ai(doc, 60, engine=engine,
                                                      settings=jobs.OperationSettings()))
    engine.installed = [AI_MODEL]
    shown = denoise.apply_ai(doc, 60, engine=engine, settings=jobs.OperationSettings())
    group = next(n for n in doc.rootNode().childNodes() if n.name() == denoise.GROUP)
    node = group.childNodes()[0]
    out["ai"] = {"shown": shown, "type": node.type(), "opacity": node.opacity(),
                 "graph": engine.graphs[-1]["types"],
                 "model": engine.graphs[-1]["inputs"]["UpscaleModelLoader"]["model_name"]}
    denoise.apply(doc, Denoise("ai", 20))
    out["ai"]["opacity_after"] = group.childNodes()[0].opacity()
    doc.close()
    return out


def __main__(args):
    try:
        result = {"ok": True, **build()}
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(os.environ["ATELIER_RESULT"], "w") as f:
        json.dump(result, f)
