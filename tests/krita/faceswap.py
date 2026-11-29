"""Headless check (run with scripts/krita-headless.sh): "Change face" swaps every face, or only
the selected ones, for the reference face with ReActor (faked), into a new layer."""
import json
import os
import traceback

from operations_fake import FakeEngine, new_document, recipes, snapshot


class CanvasWatch(FakeEngine):
    """Records the centre pixel of every uploaded image (a visible mark must never reach it)."""

    def __init__(self):
        super().__init__()
        self.centres = []

    def upload(self, path, name=None):
        from PyQt5.QtGui import QImage
        img = QImage(str(path))
        c = img.pixelColor(img.width() // 2, img.height() // 2)
        self.centres.append([c.red(), c.green(), c.blue()])
        return super().upload(path, name)


def _pixel(node, x, y):
    data = bytes(node.pixelData(x, y, 1, 1))
    return list(data[:3][::-1])


def build(out_dir):
    from krita import Selection
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations import face_swap, mark
    from krita_atelier.operations.jobs import OperationSettings

    settings = OperationSettings(steps=3)
    res = {"ok": True}
    reference = os.path.join(out_dir, "reference.png")
    ref = QImage(64, 80, QImage.Format_ARGB32)
    ref.fill(QColor(220, 180, 160))
    ref.save(reference)

    kra = os.path.join(out_dir, "faces.kra")
    doc = new_document("faces", 200, 160)
    doc.saveAs(kra)
    before = snapshot(doc)
    marked = mark.ensure_mark(doc, "remove")
    img = QImage(200, 160, QImage.Format_ARGB32)
    img.fill(QColor(230, 30, 30))
    marked.setPixelData(bytes(img.constBits().asstring(img.byteCount())), 0, 0, 200, 160)
    doc.refreshProjection()
    engine = CanvasWatch()
    result = face_swap.swap_faces(doc, reference, engine=engine, settings=settings)
    graph = next(g for g in engine.graphs if "ReActorFaceSwap" in g["types"])
    res["detail"] = {"after_swap": [sorted(g["types"]) for g in engine.graphs[1:]],
                     "denoises": [g["inputs"]["KSampler"]["denoise"] for g in engine.graphs
                                  if "KSampler" in g["types"]],
                     "layers": [n.name() for n in doc.rootNode().childNodes()][-2:],
                     "params": result.recipe.params.get("detail")}
    res["all"] = {"layer": result.layer.name(),
                  "top": doc.rootNode().childNodes()[-1].name(),
                  "uploads": [u["size"] for u in engine.uploads],
                  "canvas_centre": engine.centres[0],
                  "swap": graph["inputs"]["ReActorFaceSwap"],
                  "mask": [n.name() for n in result.layer.childNodes()],
                  "mark_visible": marked.visible(),
                  "unchanged": all(snapshot(doc).get(k) == v for k, v in before.items()),
                  "recipe": [r["operation"] for r in recipes(kra)]}
    class HyperSwapper(CanvasWatch):
        def face_swappers(self):
            return ["inswapper_128.onnx", "hyperswap_1a_256.onnx"]

    hyper_doc = new_document("faces-hyper", 200, 160)
    hyper_engine = HyperSwapper()
    hyper = face_swap.swap_faces(hyper_doc, reference, restore=False, detail=None, tone=False,
                                 texture=False, engine=hyper_engine, settings=settings)
    hyper_graph = next(g for g in hyper_engine.graphs if "ReActorFaceSwap" in g["types"])
    res["hyperswap"] = {"model": hyper_graph["inputs"]["ReActorFaceSwap"]["swap_model"],
                        "recipe": hyper.recipe.checkpoint}
    hyper_doc.close()
    names = [n.name() for n in doc.rootNode().childNodes()]
    by_name = {n.name(): n for n in doc.rootNode().childNodes()}
    tone, texture = by_name.get("Original tone"), by_name.get("Original texture")
    res["original_look"] = {
        "order": names[-4:],
        "tone": [tone.blendingMode(), [m.name() for m in tone.childNodes()]] if tone else None,
        "texture": [texture.blendingMode(), [m.name() for m in texture.childNodes()]] if texture else None,
        # the high-pass filter leaves a flat area mid-grey: only the fine texture remains
        "texture_flat": _pixel(texture, 5, 5) if texture else None,
        "tone_pixel": _pixel(tone, 5, 5) if tone else None,
        "inside": bytes(tone.childNodes()[0].pixelData(100, 80, 1, 1))[0] if tone else None,
        "outside": bytes(tone.childNodes()[0].pixelData(3, 3, 1, 1))[0] if tone else None,
        "params": {k: result.recipe.params.get(k) for k in ("tone", "texture")}}
    for node in doc.rootNode().childNodes():
        if node.name() in ("Swapped face", "Enhanced face", "Original tone", "Original texture"):
            node.remove()
    plain = FakeEngine()
    face_swap.swap_faces(doc, reference, detail=None, tone=False, texture=False, engine=plain,
                         settings=settings)
    res["no_detail"] = [sorted(g["types"]) for g in plain.graphs]
    res["no_look"] = [n.name() for n in doc.rootNode().childNodes()][-1]
    for node in doc.rootNode().childNodes():
        if node.name() == "Swapped face":
            node.remove()

    selection = Selection()
    selection.select(20, 20, 60, 60, 255)
    result = face_swap.swap_faces(doc, reference, selection=selection, restore=False, detail=None,
                                  tone=False, texture=False, engine=FakeEngine(), settings=settings)
    mask = result.layer.childNodes()[0]
    res["selected"] = {"mask": mask.name(), "type": mask.type(),
                       "inside": bytes(mask.pixelData(50, 50, 1, 1))[0],
                       "outside": bytes(mask.pixelData(150, 130, 1, 1))[0]}
    aside = Selection()  # a selection that misses the face: no detail pass on it
    aside.select(2, 2, 30, 30, 255)
    result = face_swap.swap_faces(doc, reference, selection=aside, tone=False, texture=False,
                                  engine=FakeEngine(), settings=settings)
    res["detail_aside"] = result.recipe.params["detail"]["faces"]
    res["no_reference"] = _error(lambda: face_swap.swap_faces(doc, os.path.join(out_dir, "none.png"),
                                                               engine=FakeEngine(), settings=settings))
    res["empty_reference"] = _error(lambda: face_swap.swap_faces(doc, "", engine=FakeEngine(),
                                                                  settings=settings))
    doc.close()
    return res


def _error(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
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
