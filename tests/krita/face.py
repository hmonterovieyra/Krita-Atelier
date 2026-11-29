"""Headless check (run with scripts/krita-headless.sh): face crops for the plus-face adapter and a
generate run that carries a face reference through the graph and the recipe."""
import json
import os
import traceback

from operations_fake import FakeEngine, new_document, recipes


class RecordEngine(FakeEngine):
    """FakeEngine that also keeps the raw graphs, so the adapters can be inspected."""

    def __init__(self):
        super().__init__()
        self.raw = []

    def run(self, graph, timeout=600, progress=None):
        self.raw.append(graph)
        return super().run(graph, timeout, progress)


def sample_image(path, width=200, height=160):
    from PyQt5.QtGui import QColor, QImage
    image = QImage(width, height, QImage.Format_ARGB32)
    image.fill(QColor(20, 40, 200))
    for y in range(20, 60):
        for x in range(40, 80):
            image.setPixelColor(x, y, QColor(220, 40, 30))  # the "face"
    image.save(path)
    return path


def pixel(image, x, y):
    color = image.convertToFormat(image.Format_ARGB32).pixelColor(x, y)
    return [color.red(), color.green(), color.blue()]


def build(out_dir):
    from krita_atelier.vision import analyze, face

    res = {"ok": True}
    ref = sample_image(os.path.join(out_dir, "ref.png"))
    bbox = [40 / 200, 20 / 160, 40 / 200, 40 / 160]
    cropped = face.crop(ref, bbox)
    res["crop"] = {"size": [cropped.width(), cropped.height()],
                   "center": pixel(cropped, 256, 256),
                   "corner": pixel(cropped, 5, 5)}
    huge = face.crop(ref, [0.0, 0.0, 1.0, 1.0])
    res["huge"] = {"size": [huge.width(), huge.height()]}
    centred = face.center(ref)
    res["center"] = {"size": [centred.width(), centred.height()], "center": pixel(centred, 256, 256)}
    res["errors"] = {"bad_box": _error(lambda: face.crop(ref, [0.1, 0.2])),
                     "empty_box": _error(lambda: face.crop(ref, [0.1, 0.2, 0, 0.2])),
                     "missing_file": _error(lambda: face.crop("nope.png", bbox)),
                     "no_face": _error(lambda: face.crop_from_analysis(
                         analyze.ReferenceAnalysis(data=analyze.normalize({"subjects": ["cat"]}),
                                                   path=ref)))}

    analysis = analyze.ReferenceAnalysis(
        data=analyze.normalize({"faces": [{"description": "a face", "bbox": bbox}]}), path=ref)
    from_analysis = face.crop_from_analysis(analysis)
    res["analysis"] = {"size": [from_analysis.width(), from_analysis.height()],
                       "center": pixel(from_analysis, 256, 256)}
    no_box = analyze.ReferenceAnalysis(
        data=analyze.normalize({"faces": [{"description": "a face"}]}), path=ref)
    res["analysis_center"] = face.crop_from_analysis(no_box).size().width()

    doc = new_document("face-it", 200, 160)
    kra = os.path.join(out_dir, "face.kra")
    doc.saveAs(kra)
    doc.waitForDone()
    engine = RecordEngine()
    from krita_atelier.operations.generate import generate
    from krita_atelier.operations.jobs import OperationSettings
    result = generate(doc, "a woman in a red dress", references=[(ref, 0.4)],
                      face_references=[(ref, 0.8)], seed=3, engine=engine,
                      settings=OperationSettings(steps=3))
    adapters = [node["inputs"]["ipadapter_file"] for node in engine.raw[0].values()
                if node["class_type"] == "IPAdapterModelLoader"]
    res["generate"] = {
        "adapters": adapters,
        "top_level": [n.name() for n in doc.rootNode().childNodes()],
        "recipe_references": result.recipe.references,
        "face_uploads": [u["name"] for u in engine.uploads if "face" in (u["name"] or "")],
    }
    doc.close()
    res["recipe"] = [r for r in recipes(kra) if r["operation"] == "generate"][-1]["references"]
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
