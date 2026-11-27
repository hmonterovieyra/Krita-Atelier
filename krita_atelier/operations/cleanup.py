"""Remove -> Clean up the photo: find what dirties it into the cleanup mark, then fill the mark.

1. `find`: SAM 3.1 looks for every chosen clutter category (vision.clutter) and paints what it
   finds into the "cleanup" mark, added to what is painted; the user retouches it.
2. `clean`: MAT fills the mark with no prompt, in 512 px tiles at a working size of at most
   plan.CLEANUP_MAX_SIDE, on a "Cleaned" layer limited by a transparency mask.

Checked on a real image (a street with cables, poles and lamps): SAM needs up to 40 instances to
find most cables; Klein turned the grey patches into beams, MAT removed them. Requires Krita and
PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtGui import QImage, QPainter

from dataclasses import dataclass, field

from ..comfyui import workflows as wf
from ..vision import clutter, detect, segment
from ..workbench import nodes
from ..workbench.compose import add_refine_layer
from . import _krita, jobs, mark, mask_layers, masked, plan, preview, progress

OPERATION = "cleanup"
LAYER = ("Cleaned", "Cleaned area")
FIND_LIMIT = 40  # instances per concept: 8 found only part of the cables of a street
FIND_STAGES = ("upload", "segment", "masks")
CLEAN_STAGES = ("upload", "fill", "layers")


@dataclass
class Found:
    """What `find` painted into the cleanup mark: {concept: instances found} and each instance
    as a mask_layers.Piece over the whole document, labelled by its clutter category."""
    counts: dict
    pieces: list = field(default_factory=list)


def find(doc, categories, engine=None, settings=None, on_progress=None):
    """Paint every instance of the chosen categories into the cleanup mark; returns a Found.
    The mark is left as it was when nothing is found."""
    concepts = clutter.concepts(categories)
    engine, settings = _krita.defaults(engine, settings)
    stages = progress.Stages(on_progress, FIND_STAGES)
    stages.start("upload")
    with _krita.scratch() as folder, preview.hidden(doc):
        image, _ = segment.upload_canvas(engine, detect._canvas(doc), folder, OPERATION)
    stages.start("segment")
    found = detect.segment_concepts(engine, image, concepts, (doc.width(), doc.height()),
                                    settings.timeout, limit=FIND_LIMIT)
    stages.start("masks")
    masks = [obj.mask for objects in found.values() for obj in objects]
    if masks:
        mark.mark_from_masks(doc, OPERATION, masks)
    rect = (0, 0, doc.width(), doc.height())
    pieces = [mask_layers.piece_of(clutter.category_of(name), obj.mask, obj.bbox, rect)
              for name, objects in found.items() for obj in objects]
    return Found({name: len(objects) for name, objects in found.items()},
                 [piece for piece in pieces if piece is not None])


def _covers(mask, box):
    x, y, w, h = box
    return any(value >= 128 for value in nodes._packed(mask.copy(x, y, w, h), 1))


def clean(doc, selection, seed=None, engine=None, settings=None, on_progress=None):
    """Fill the cleanup mark (or the selection) with MAT on a "Cleaned" layer; the mark is
    consumed."""
    masked.check_selection(selection, "clean up needs a mark or a selection over what to remove")
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    stages = progress.Stages(on_progress, CLEAN_STAGES)
    width, height = doc.width(), doc.height()
    grow = plan.cleanup_grow(width, height)
    full = (0, 0, width, height)
    mask = _krita.softened_mask(selection, full, grow, 0)
    size = plan.cleanup_size(width, height)
    small_mask = (mask if size == (width, height) else _krita.scaled(mask, *size)
                  ).convertToFormat(QImage.Format_Grayscale8)
    tiles = [box for box in plan.tile_boxes(*size) if _covers(small_mask, box)]

    with mark.hidden_marks(doc, OPERATION):
        stages.start("upload")
        canvas = _krita.projection(doc)
        small = canvas if size == (width, height) else _krita.scaled(canvas, *size)
        with _krita.scratch() as folder:
            uploads = [(_krita.upload(engine, small.copy(*box), folder, OPERATION, "tile"),
                        _krita.upload(engine, _krita.engine_mask(small_mask.copy(*box)), folder,
                                      OPERATION, "mask")) for box in tiles]
        graph, saves = wf.mat_fill(uploads, seed=seed)
        stages.start("fill")
        result = engine.run_nodes(graph, timeout=settings.timeout)
        if result.error is not None:
            raise RuntimeError(f"ComfyUI job failed: {result.error[1]}")
        filled = small.convertToFormat(QImage.Format_ARGB32)
        painter = QPainter(filled)
        for box, save in zip(tiles, saves):
            tile = QImage.fromData(engine.download(result.outputs[save][0]), "PNG")
            painter.drawImage(box[0], box[1], _krita.scaled(tile, box[2], box[3]))
        painter.end()
        if size != (width, height):
            filled = _krita.scaled(filled, width, height)
        stages.start("layers")
        layer = add_refine_layer(doc, filled, _krita.softened_mask(selection, full, grow, 1),
                                 name=LAYER[0], mask_name=LAYER[1])
    mark.discard_mark(doc, OPERATION)
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    recipe = jobs.build_recipe(OPERATION, "", None, settings, seed,
                               {"selection": list(bbox), "grow": grow, "working_size": list(size),
                                "tiles": [list(box) for box in tiles]}, model=wf.MAT_MODEL)
    return _krita.finish(doc, layer, recipe, [], settings)
