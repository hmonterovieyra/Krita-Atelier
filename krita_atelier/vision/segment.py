"""Segment objects of the document with SAM 3.1 (through ComfyUI) and turn them into Krita masks.

The projection is uploaded once per prompt; every mask the graph saves becomes a grayscale image
at document size, a selection, or a transparency mask, so per-object colour and per-region
techniques can be built on top without leaving Krita.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from dataclasses import dataclass

from PyQt5.QtGui import QImage

from ..comfyui import workflows as wf
from ..comfyui.client import ComfyError
from ..operations import _krita, jobs, plan, progress
from ..workbench import nodes

STAGES = ("upload", "segment", "masks")
THRESHOLD = 127


@dataclass(frozen=True)
class SegmentedObject:
    name: str
    mask: QImage  # Grayscale8, document size
    bbox: tuple  # x, y, width, height in document pixels


def _thresholded(mask):
    """Binary 0/255 alpha copy of a grayscale mask (pixels above THRESHOLD keep the paint)."""
    return bytes(nodes.gray_bytes(mask)).translate(
        bytes([0] * (THRESHOLD + 1) + [255] * (256 - THRESHOLD - 1)))


def mask_bbox(mask):
    """(x, y, width, height) of the painted pixels of a mask, or None."""
    box = plan.paint_bbox(mask.width(), mask.height(), _thresholded(mask))
    return box


def _decode(data, name):
    image = QImage.fromData(data, "PNG")
    if image.isNull():
        raise ComfyError(f"the segmentation of {name!r} returned an image Krita cannot read")
    return image.convertToFormat(QImage.Format_Grayscale8)


def _objects(pngs, name):
    objects = []
    for png in pngs:
        mask = _decode(png, name)
        box = mask_bbox(mask)
        if box is not None:
            objects.append(SegmentedObject(name=name, mask=mask, bbox=box))
    return objects


NO_MATCH = "out of bounds for dimension 0 with size 0"  # SAM 3.1 when nothing matches the prompt


def masks_or_none(engine, graph, timeout):
    """The mask PNGs of a SAM 3.1 graph; [] when nothing matched (ComfyUI fails on an empty
    detection instead of returning no mask). Any other failure is raised."""
    try:
        return jobs.run_all(engine, graph, timeout)
    except ComfyError as exc:
        if NO_MATCH in str(exc):
            return []
        raise


def _run(doc, graph, engine, settings, on_progress):
    stages = progress.Stages(on_progress, STAGES)
    stages.start("upload")
    with _krita.scratch() as folder:
        image = _krita.upload(engine, _krita.projection(doc), folder, "segment", "image")
    graph = graph(image)
    stages.start("segment")
    pngs = masks_or_none(engine, graph, settings.timeout)
    stages.start("masks")
    return pngs


def find(doc, text, engine=None, settings=None, on_progress=None):
    """Every instance of what `text` describes, as (mask, box) pairs at document size."""
    engine, settings = _krita.defaults(engine, settings)
    text = (text or "").strip()
    if not text:
        raise ValueError("segmentation needs a description of the object")
    pngs = _run(doc, lambda image: wf.sam3_detect(image, text=text), engine, settings, on_progress)
    return _objects(pngs, text)


def find_in_box(doc, box, engine=None, settings=None, on_progress=None):
    """The object inside `box` (x, y, width, height in document pixels), or None."""
    engine, settings = _krita.defaults(engine, settings)
    box = tuple(int(value) for value in box)
    if len(box) != 4 or box[2] <= 0 or box[3] <= 0:
        raise ValueError(f"segmentation box must be (x, y, width, height), got {box}")
    pngs = _run(doc, lambda image: wf.sam3_detect(image, boxes=[box], individual_masks=False),
                engine, settings, on_progress)
    objects = _objects(pngs, "object")
    return max(objects, key=lambda obj: obj.bbox[2] * obj.bbox[3], default=None)


def normalized_box(box, width, height):
    """(x, y, w, h) as 0..1 fractions of the document (what the vision analysis returns) to pixels."""
    x, y, w, h = (float(value) for value in box)
    return (int(round(x * width)), int(round(y * height)),
            max(1, int(round(w * width))), max(1, int(round(h * height))))


def selection(obj):
    """A Krita Selection for a segmented object's mask."""
    alpha = QImage(bytes(nodes.gray_bytes(obj.mask)), obj.mask.width(), obj.mask.height(),
                   obj.mask.width(), QImage.Format_Alpha8).copy()
    return _krita.selection_from_alpha(alpha, 0, 0)


def transparency_mask(obj):
    """Grayscale8 image ready for a layer's transparency mask."""
    return obj.mask
