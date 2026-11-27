"""Headless check (run with scripts/krita-headless.sh): SAM 3.1 segmentation with a fake engine
that answers mask PNGs, and the selection/box conversions around it."""
import json
import os
import traceback

from operations_fake import new_document


class SegmentEngine:
    """Answers every run with the prepared grayscale masks as PNG outputs."""

    def __init__(self, masks):
        self.masks, self.graphs, self.raw_graphs, self._results = masks, [], [], {}
        self.sizes, self._size = [], None

    def upload(self, path, name=None):
        from PyQt5.QtGui import QImage
        image = QImage(str(path))
        self._size = (image.width(), image.height())
        self.sizes.append(list(self._size))
        return name

    def run(self, graph, timeout=600, progress=None):
        from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
        self.raw_graphs.append(graph)
        self.graphs.append({node["class_type"]: {key: value for key, value in node["inputs"].items()
                                                 if not isinstance(value, list)}
                            for node in graph.values()})
        from PyQt5.QtCore import Qt
        images = []
        for index, mask in enumerate(self.masks):
            if self._size is not None:  # SAM answers at the size of the image it was given
                mask = mask.scaled(*self._size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            data = QByteArray()
            buffer = QBuffer(data)
            buffer.open(QIODevice.WriteOnly)
            mask.save(buffer, "PNG")
            name = f"mask-{index}.png"
            self._results[name] = bytes(data)
            images.append({"filename": name})
        return images

    def download(self, image):
        return self._results[image["filename"]]


def mask_image(width, height, rects):
    from PyQt5.QtGui import QColor, QImage
    image = QImage(width, height, QImage.Format_Grayscale8)
    image.fill(QColor(0, 0, 0))
    for x, y, w, h in rects:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                image.setPixelColor(xx, yy, QColor(255, 255, 255))
    return image


def build(out_dir):
    from krita_atelier.operations.jobs import OperationSettings
    from krita_atelier.vision import segment

    settings = OperationSettings(steps=3)
    doc = new_document("segment-it", 120, 80)
    res = {"ok": True}

    object_a = mask_image(120, 80, [(10, 10, 20, 10)])
    object_b = mask_image(120, 80, [(60, 40, 10, 10)])
    engine = SegmentEngine([object_a, object_b])
    objects = segment.find(doc, "cat", engine=engine, settings=settings)
    detected = engine.graphs[0]["SAM3_Detect"]
    res["find"] = {"count": len(objects), "bboxes": [list(obj.bbox) for obj in objects],
                   "names": [obj.name for obj in objects],
                   "checkpoint": engine.graphs[0]["CheckpointLoaderSimple"]["ckpt_name"],
                   "detect": detected}
    selection = segment.selection(objects[0])
    res["selection"] = {"bounds": [selection.x(), selection.y(), selection.width(), selection.height()],
                        "inside": bytes(selection.pixelData(15, 12, 1, 1))[0],
                        "outside": bytes(selection.pixelData(2, 2, 1, 1))[0]}

    box_engine = SegmentEngine([object_b])
    found = segment.find_in_box(doc, (55, 35, 20, 20), engine=box_engine, settings=settings)
    box_inputs = node_inputs(box_engine.raw_graphs[0], "SAM3_Detect")
    res["box"] = {"bbox": list(found.bbox),
                  "detect": {k: box_inputs[k] for k in ("threshold", "refine_iterations",
                                                        "individual_masks")},
                  "box_node": _box(box_engine.raw_graphs[0], box_inputs["bboxes"])}
    res["normalized"] = list(segment.normalized_box([0.5, 0.5, 0.25, 0.25], 120, 80))

    empty_engine = SegmentEngine([mask_image(120, 80, [])])
    res["empty"] = len(segment.find(doc, "nothing", engine=empty_engine, settings=settings))
    big = new_document("segment-big", 2000, 1000)
    big_engine = SegmentEngine([mask_image(2000, 1000, [(400, 200, 600, 700)])])
    big_objects = segment.find(big, "person", engine=big_engine, settings=settings)
    big_box_engine = SegmentEngine([mask_image(2000, 1000, [(400, 200, 600, 700)])])
    big_in_box = segment.find_in_box(big, (400, 200, 600, 700), engine=big_box_engine,
                                     settings=settings)
    res["big"] = {"uploaded": big_engine.sizes,
                  "mask": [big_objects[0].mask.width(), big_objects[0].mask.height()],
                  "box": list(big_objects[0].bbox),
                  "graph_box": _box(big_box_engine.raw_graphs[0],
                                    node_inputs(big_box_engine.raw_graphs[0], "SAM3_Detect")["bboxes"]),
                  "box_found": list(big_in_box.bbox)}
    big.close()
    res["errors"] = {"no_text": _error(lambda: segment.find(doc, "  ", engine=empty_engine,
                                                             settings=settings)),
                     "bad_box": _error(lambda: segment.find_in_box(doc, (1, 2, 0, 4),
                                                                   engine=empty_engine,
                                                                   settings=settings))}
    res["stages"] = []
    segment.find(doc, "cat", engine=SegmentEngine([object_a]), settings=settings,
                 on_progress=lambda event: res["stages"].append([event.stage, event.index, event.count]))
    doc.close()
    return res


def node_inputs(graph, class_type):
    return next(node["inputs"] for node in graph.values() if node["class_type"] == class_type)


def _error(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - the error is the observed effect
        return f"{type(exc).__name__}: {exc}"
    return None


def _box(graph, link):
    """The box a SAM3_Detect input links to: [class, its inputs] (ComfyUI wants a node)."""
    node = graph[link[0]]
    return [node["class_type"], node["inputs"]]


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f, default=str)
