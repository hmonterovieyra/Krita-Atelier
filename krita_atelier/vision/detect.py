"""The Detect tab's engine side: find every concept of a listing with SAM 3.1 and build the tree.

The canvas (marks hidden) is uploaded once and each concept is segmented once; every instance
keeps its document-size mask, so the chosen items can become an operation's mark or a selection.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from dataclasses import dataclass, field

from PyQt5.QtGui import QImage

from ..comfyui import workflows as wf
from ..comfyui.client import ComfyError
from ..operations import _krita, mark, plan, preview, progress
from ..workbench import nodes
from . import inventory, segment

STAGES = ("upload", "segment", "masks")


@dataclass
class Detection:
    items: list = field(default_factory=list)  # inventory.Item, objects followed by their parts
    masks: dict = field(default_factory=dict)  # item key -> Grayscale8 mask at document size


def _canvas(doc):
    shown = [node for node in mark.marks(doc) if node.visible()]
    for node in shown:
        node.setVisible(False)
    try:
        if shown:
            doc.refreshProjection()
        return _krita.projection(doc)
    finally:
        for node in shown:
            node.setVisible(True)
        if shown:
            doc.refreshProjection()


def segment_concepts(engine, image, names, size, timeout, limit=wf.SAM3_MAX_DETECTIONS,
                     individual=True):
    """{concept: [SegmentedObject at `size`]} for every concept of `names` on the uploaded
    `image`, up to `limit` instances each; a concept SAM cannot find gets []."""
    found = {}
    pending = list(dict.fromkeys(names))
    while pending:
        # one graph for every concept left: SAM 3.1 loads once (about 3x faster than one job each)
        graph, outputs = wf.sam3_detect_many(image, pending, limit=limit, individual=individual)
        result = engine.run_nodes(graph, timeout=timeout)
        for name, node_ids in outputs.items():
            images = result.outputs.get(node_ids[-1])
            if images is not None:
                found[name] = segment._objects([engine.download(png) for png in images], name,
                                               size)
        if result.error is not None:
            node, message = result.error
            owner = next((name for name, ids in outputs.items() if node in ids), None)
            if segment.NO_MATCH not in message or owner is None:
                raise ComfyError(f"ComfyUI job failed: {message}")
            found[owner] = []  # nothing matched it; ComfyUI stopped there, the rest runs again
        else:
            for name in pending:
                found.setdefault(name, [])
        pending = [name for name in pending if name not in found]
    return found


def detect(doc, listing, engine=None, settings=None, on_progress=None):
    """Every instance of every object and part of `listing` ([(object, [parts])])."""
    engine, settings = _krita.defaults(engine, settings)
    stages = progress.Stages(on_progress, STAGES)
    stages.start("upload")
    with _krita.scratch() as folder, preview.hidden(doc):
        image, _ = segment.upload_canvas(engine, _canvas(doc), folder, "detect")
    stages.start("segment")
    objects = segment_concepts(engine, image, inventory.concepts(listing),
                               (doc.width(), doc.height()), settings.timeout)
    found = {name: [obj.bbox for obj in objs] for name, objs in objects.items()}
    masks = {(name, index): obj.mask for name, objs in objects.items()
             for index, obj in enumerate(objs)}
    stages.start("masks")
    items = inventory.build_tree(listing, found)
    return Detection(items, {item.key: masks[(item.name, item.index)] for item in items})


def mask_box(mask):
    return segment.mask_bbox(mask)


def union_alpha(masks, width, height):
    """The chosen masks as one Alpha8 image (0/255) at document size."""
    union = plan.union_masks(width, height, [bytes(nodes.gray_bytes(m)) for m in masks])
    return QImage(union, width, height, width, QImage.Format_Alpha8).copy()


def union_gray(masks, width, height):
    """The chosen masks as one Grayscale8 image (0/255) at document size: a subject made of
    several detected items."""
    union = plan.union_masks(width, height, [bytes(nodes.gray_bytes(m)) for m in masks])
    return QImage(union, width, height, width, QImage.Format_Grayscale8).copy()


def selection_from_masks(masks):
    """A Krita selection of the union of the chosen masks."""
    first = masks[0]
    return _krita.selection_from_alpha(union_alpha(masks, first.width(), first.height()), 0, 0)
