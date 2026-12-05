"""Landscape > Clean up the scene > Remove clutter: find what dirties it into the cleanup mark, then fill the mark.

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
from ..workbench import cables as wires
from ..workbench import nodes
from ..workbench.compose import add_refine_layer
from . import _krita, jobs, mark, mask_layers, masked, plan, preview, progress

OPERATION = "cleanup"
LAYER = ("Cleaned", "Cleaned area")
FIND_LIMIT = 40  # instances per concept: 8 found only part of the cables of a street
FIND_STAGES = ("upload", "segment", "masks")
CLEAN_STAGES = ("upload", "fill", "layers")
LINES = "lines"  # the piece of the cables found as lines (clutter.lines)
SKY = "sky"  # cables are looked for as lines only in the sky (a window frame, a curb are not)
LINE_NEAR = 100  # ... closed over gaps up to about twice the working long side / this (SAM
# leaves the cables out of the sky)
LINE_SIDE = 1600  # cables are looked for as lines at this long side at most
LINE_BLUR = 100  # the surroundings: the working long side / this (wide: a line darkens a small one)
LINE_THICK = 400  # thicker than the working long side / this is not a cable (a pole, a roof)
LINE_LENGTH = 20  # a cable is at least the working long side / this long
LINE_GROW = 2  # px at the working size around a line found, so the fill takes its edge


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
        canvas = detect._canvas(doc)
        image, _ = segment.upload_canvas(engine, canvas, folder, OPERATION)
    stages.start("segment")
    lines_wanted = "cables" in categories  # SAM finds part of a street's cables: the rest as lines
    asked = concepts + ([SKY] if lines_wanted and SKY not in concepts else [])
    found = detect.segment_concepts(engine, image, asked, (doc.width(), doc.height()),
                                    settings.timeout, limit=FIND_LIMIT)
    skies = [obj.mask for obj in found.pop(SKY, [])] if SKY not in concepts else []
    stages.start("masks")
    masks = [obj.mask for objects in found.values() for obj in objects]
    rect = (0, 0, doc.width(), doc.height())
    pieces = [mask_layers.piece_of(clutter.category_of(name), obj.mask, obj.bbox, rect)
              for name, objects in found.items() for obj in objects]
    counts = {name: len(objects) for name, objects in found.items()}
    if lines_wanted and skies:
        lines, box, count = _krita.off_gui(engine, cable_lines, canvas, skies)
        if count:
            masks.append(lines)
            pieces.append(mask_layers.piece_of(LINES, lines, box, rect))
            counts[LINES] = count
    if masks:
        mark.mark_from_masks(doc, OPERATION, masks)
    return Found(counts, [piece for piece in pieces if piece is not None])


def cable_lines(canvas, skies):
    """(mask at the canvas's size, its box, how many lines) of the dark thin long lines over a
    light background (workbench.cables) in the sky (SAM's `skies`, document masks, or near it),
    found at a working size and grown a little. Pure work (QImage and bytes): it runs off the
    GUI thread. Measured on real streets: alone it took window frames and curbs for cables."""
    width, height = canvas.width(), canvas.height()
    w, h = plan.fit_long_side(width, height, min(LINE_SIDE, max(width, height)), multiple=1)
    gray = _krita.scaled(canvas, w, h).convertToFormat(QImage.Format_Grayscale8)
    side = max(w, h)
    local = nodes.gray_bytes(nodes.blurred(gray, max(3, side // LINE_BLUR)))
    found = wires.ridges(nodes.gray_bytes(gray), local)
    blur = lambda data, by: nodes.gray_bytes(nodes.blurred(nodes.gray_image(data, w, h), by))  # noqa: E731
    reach = max(2, side // LINE_THICK)
    core = blur(found, reach).translate(bytes(0 if v < 200 else 255 for v in range(256)))
    thick = blur(core, reach).translate(bytes([0] + [255] * 255))
    sky = bytes(w * h)
    for mask in skies:
        small = _krita.scaled(mask, w, h).convertToFormat(QImage.Format_Grayscale8)
        sky = bytes(map(max, sky, nodes.gray_bytes(small)))
    # the sky closed (grown, then shrunk): a gap with sky on both sides (a cable) is in it, the
    # edge of a roof or a facade against the sky (sky on one side) is not
    reach_sky = max(2, side // LINE_NEAR)
    grown_sky = blur(sky, reach_sky).translate(bytes([0] + [255] * 255))
    closed = blur(grown_sky, reach_sky).translate(bytes(0 if v < 250 else 255 for v in range(256)))
    thin = bytes(f if t < 128 and n >= 128 else 0 for f, t, n in zip(found, thick, closed))
    kept, parts = wires.long_parts(thin, w, h, max(8, side // LINE_LENGTH))
    if not parts:
        return None, None, 0
    grown = blur(kept, LINE_GROW + 1).translate(bytes([0] + [255] * 255))
    mask = _krita.scaled(nodes.gray_image(grown, w, h), width, height).convertToFormat(
        QImage.Format_Grayscale8)
    sx, sy = width / w, height / h
    x0 = min(x for x, _y, _w, _h in parts)
    y0 = min(y for _x, y, _w, _h in parts)
    x1 = max(x + pw for x, _y, pw, _h in parts)
    y1 = max(y + ph for _x, y, _w, ph in parts)
    grow = LINE_GROW + 1
    box = (max(0, int((x0 - grow) * sx)), max(0, int((y0 - grow) * sy)),
           min(width, int((x1 + grow) * sx) + 1), min(height, int((y1 + grow) * sy) + 1))
    return mask, (box[0], box[1], box[2] - box[0], box[3] - box[1]), len(parts)


def _covers(mask, box):
    x, y, w, h = box
    return any(value >= 128 for value in nodes._packed(mask.copy(x, y, w, h), 1))


def clean(doc, selection, seed=None, engine=None, settings=None, on_progress=None, fill="mat",
          operation=OPERATION, layer=LAYER):
    """Fill the cleanup mark (or the selection) on a "Cleaned" layer with the `fill` model
    ("mat" or "lama", workflows.FILLS); the mark is consumed. `operation` and `layer` (its layer
    and mask names) let another mark use the same fill: Remove with Klein and "Cover and fill"
    with nothing named (Klein kept the flat grey patch as an object on a real photo)."""
    masked.check_selection(selection, "clean up needs a mark or a selection over what to remove")
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    listing = getattr(engine, "inpaint_models", None) if fill != "mat" else None
    model = wf.fill_model(fill, listing() if listing is not None else [])
    stages = progress.Stages(on_progress, CLEAN_STAGES)
    width, height = doc.width(), doc.height()
    grow = plan.cleanup_grow(width, height)
    full = (0, 0, width, height)
    mask = _krita.softened_mask(selection, full, grow, 0)
    size = plan.cleanup_size(width, height)
    small_mask = (mask if size == (width, height) else _krita.scaled(mask, *size)
                  ).convertToFormat(QImage.Format_Grayscale8)
    tiles = [box for box in plan.tile_boxes(*size) if _covers(small_mask, box)]

    with mark.hidden_marks(doc, operation):
        stages.start("upload")
        canvas = _krita.projection(doc)
        small = canvas if size == (width, height) else _krita.scaled(canvas, *size)
        with _krita.scratch() as folder:
            uploads = [(_krita.upload(engine, small.copy(*box), folder, operation, "tile"),
                        _krita.upload(engine, _krita.engine_mask(small_mask.copy(*box)), folder,
                                      operation, "mask")) for box in tiles]
        graph, saves = wf.mat_fill(uploads, seed=seed, model=model)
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
        result_layer = add_refine_layer(doc, filled,
                                        _krita.softened_mask(selection, full, grow, 1),
                                        name=layer[0], mask_name=layer[1])
    mark.consume(doc, operation, selection)
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    recipe = jobs.build_recipe(operation, "", None, settings, seed,
                               {"selection": list(bbox), "grow": grow, "working_size": list(size),
                                "tiles": [list(box) for box in tiles]}, model=model)
    return _krita.finish(doc, result_layer, recipe, [], settings)
