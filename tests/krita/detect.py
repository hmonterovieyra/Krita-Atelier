"""Headless check (run with scripts/krita-headless.sh): the Detect tab's engine side. SAM 3.1 is
faked per concept; the canvas is uploaded once; the tree hangs parts from their objects; the
chosen items become an operation's mark (its colour, added to what is painted) or a selection."""
import json
import os
import traceback

from operations_fake import new_document
from segment import mask_image


def _concept(text):
    """The concept SAM 3 reads from "name:N" (N = how many instances to return)."""
    name, _, limit = text.rpartition(":")
    assert name and limit == "8", f"SAM prompt without its instance limit: {text!r}"
    return name


class ConceptEngine:
    """Answers SAM 3.1 graphs with the masks prepared for each text prompt. `run_nodes` behaves
    like ComfyUI: outputs in node order, stopping at a prompt listed in `no_match`."""

    def __init__(self, masks, no_match=()):
        self.masks, self.uploads, self.prompts, self._results = masks, [], [], {}
        self.no_match, self.runs, self.sizes, self._size = set(no_match), [], [], None

    def _png(self, name, mask):
        from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, Qt
        if self._size is not None:  # SAM answers at the size of the image it was given
            mask = mask.scaled(*self._size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        mask.save(buffer, "PNG")
        self._results[name] = bytes(data)
        return {"filename": name}

    def run_nodes(self, graph, timeout=600):
        from krita_atelier.comfyui.client import NodeResults
        texts = {nid: _concept(n["inputs"]["text"]) for nid, n in graph.items()
                 if n["class_type"] == "CLIPTextEncode"}
        detects = {nid: texts[n["inputs"]["conditioning"][0]] for nid, n in graph.items()
                   if n["class_type"] == "SAM3_Detect"}
        to_image = {nid: detects[n["inputs"]["mask"][0]] for nid, n in graph.items()
                    if n["class_type"] == "MaskToImage"}
        saves = [(nid, to_image[n["inputs"]["images"][0]]) for nid, n in sorted(graph.items(), key=lambda kv: int(kv[0]))
                 if n["class_type"] == "SaveImage"]
        self.runs.append([text for _, text in saves])
        outputs = {}
        for nid, text in saves:
            self.prompts.append(text)
            if text in self.no_match:
                detect_id = next(d for d, t in detects.items() if t == text)
                return NodeResults(outputs, (detect_id, "index 0 is out of bounds for dimension 0 with size 0"))
            masks = self.masks.get(text, [])
            if masks:
                outputs[nid] = [self._png(f"{text}-{i}.png", m) for i, m in enumerate(masks)]
            else:
                outputs[nid] = [self._png(f"{text}-empty.png", mask_image(120, 80, []))]
        return NodeResults(outputs)

    def upload(self, path, name=None):
        from PyQt5.QtGui import QImage
        image = QImage(str(path))
        self.uploads.append(name)
        self._size = (image.width(), image.height())
        self.sizes.append(list(self._size))
        return name

    def run(self, graph, timeout=600, progress=None):
        from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
        text = _concept(next(n["inputs"]["text"] for n in graph.values()
                             if n["class_type"] == "CLIPTextEncode"))
        self.prompts.append(text)
        images = []
        for index, mask in enumerate(self.masks.get(text, [])):
            data = QByteArray()
            buffer = QBuffer(data)
            buffer.open(QIODevice.WriteOnly)
            mask.save(buffer, "PNG")
            name = f"{text}-{index}.png"
            self._results[name] = bytes(data)
            images.append({"filename": name})
        return images or [{"filename": "empty"}]

    def download(self, image):
        if image["filename"] == "empty":
            from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
            data = QByteArray()
            buffer = QBuffer(data)
            buffer.open(QIODevice.WriteOnly)
            mask_image(120, 80, []).save(buffer, "PNG")
            return bytes(data)
        return self._results[image["filename"]]


def pixel(doc, node, x, y):
    data = bytes(node.pixelData(x, y, 1, 1))
    return [data[2], data[1], data[0], data[3]]  # BGRA -> RGBA


def build(out_dir):
    from krita_atelier.operations import mark
    from krita_atelier.operations.jobs import OperationSettings
    from krita_atelier.vision import detect

    settings = OperationSettings(steps=3)
    doc = new_document("detect-it", 120, 80)
    res = {"ok": True}
    engine = ConceptEngine({
        "person": [mask_image(120, 80, [(10, 5, 40, 70)])],
        "face": [mask_image(120, 80, [(20, 8, 15, 15)]), mask_image(120, 80, [(85, 42, 10, 10)])],
        "hand": [mask_image(120, 80, [(12, 50, 8, 8)])],
        "dog": [mask_image(120, 80, [(80, 40, 30, 30)])],
    })
    listing = [("person", ["face", "hand", "foot"]), ("dog", ["face"])]
    found = detect.detect(doc, listing, engine=engine, settings=settings)
    res["tree"] = [[i.key, i.name, i.parent, list(i.bbox)] for i in found.items]
    res["uploads"] = len(engine.uploads)
    res["prompts"] = engine.prompts
    res["runs"] = engine.runs
    res["mask_box"] = list(detect.mask_box(found.masks["hand-1"]))

    chosen = [found.masks["face-1"], found.masks["hand-1"]]
    node = mark.mark_from_masks(doc, "replace", chosen)
    res["mark"] = {"name": node.name(), "inside": pixel(doc, node, 25, 12),
                   "hand": pixel(doc, node, 14, 52)[3], "outside": pixel(doc, node, 70, 5)[3],
                   "active": doc.activeNode().name() if doc.activeNode() else None}
    mark.mark_from_masks(doc, "replace", [found.masks["dog-1"]])  # added to what is painted
    node = mark.find_mark(doc, "replace")
    res["mark_added"] = [pixel(doc, node, 25, 12)[3], pixel(doc, node, 95, 60)[3]]
    res["mark_selection"] = list(mark.mark_selection(doc, "replace").x() for _ in [0])
    from krita_atelier.operations import preview
    shown = preview.show(doc, [found.masks["face-1"]])
    top = doc.rootNode().childNodes()[-1]
    res["preview"] = {"name": shown.name(), "top": top.name(), "inside": pixel(doc, shown, 25, 12),
                      "outside": pixel(doc, shown, 70, 70)[3], "locked": shown.locked(),
                      "opacity": shown.opacity(), "is_mark": shown in mark.marks(doc)}
    preview.show(doc, [found.masks["hand-1"]])  # a new choice replaces the old one
    node = preview.find(doc)
    res["preview_replaced"] = [pixel(doc, node, 25, 12)[3], pixel(doc, node, 14, 52)[3],
                               sum(1 for n in doc.rootNode().childNodes() if n.name() == preview.PREVIEW_LAYER)]
    res["preview_cleared"] = [preview.clear(doc), preview.find(doc) is None, preview.clear(doc)]
    preview.show(doc, [found.masks["face-1"]])
    res["preview_empty_clears"] = preview.show(doc, []) is None and preview.find(doc) is None
    big = new_document("detect-big", 2000, 1000)  # a photo larger than the GPU can segment
    big_engine = ConceptEngine({"person": [mask_image(2000, 1000, [(400, 200, 600, 700)])]})
    big_found = detect.detect(big, [("person", [])], engine=big_engine, settings=settings)
    big_mask = big_found.masks["person-1"]
    res["big"] = {"uploaded": big_engine.sizes, "mask": [big_mask.width(), big_mask.height()],
                  "box": list(detect.mask_box(big_mask))}
    big.close()
    sel = detect.selection_from_masks(chosen)
    res["selection"] = [sel.x(), sel.y(), sel.width(), sel.height()]
    res["empty"] = len(detect.detect(doc, [("ghost", [])], engine=ConceptEngine({}),
                                     settings=settings).items)

    no_match_engine = ConceptEngine(engine.masks, no_match={"foot"})
    no_match = detect.detect(doc, listing, engine=no_match_engine, settings=settings)
    res["no_match"] = [i.key for i in no_match.items]
    res["no_match_runs"] = no_match_engine.runs

    class DownEngine(ConceptEngine):
        def run_nodes(self, graph, timeout=600):
            from krita_atelier.comfyui.client import ComfyError
            raise ComfyError("ComfyUI not reachable at http://127.0.0.1:8188: refused")

    class FailingEngine(ConceptEngine):
        def run_nodes(self, graph, timeout=600):
            from krita_atelier.comfyui.client import NodeResults
            return NodeResults({}, ("3", "CUDA out of memory"))
    try:
        detect.detect(doc, listing, engine=FailingEngine({}), settings=settings)
        res["failing"] = "no error"
    except Exception as exc:  # noqa: BLE001 - the error is the observed effect
        res["failing"] = f"{type(exc).__name__}: {exc}"
    try:
        detect.detect(doc, listing, engine=DownEngine({}), settings=settings)
        res["down"] = "no error"
    except Exception as exc:  # noqa: BLE001 - the error is the observed effect
        res["down"] = type(exc).__name__
    doc.close()
    return res


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f, default=str)
