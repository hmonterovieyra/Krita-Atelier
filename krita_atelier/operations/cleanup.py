"""Landscape > Clean up the scene > Remove clutter.

`remove_with_klein` (the main way): FLUX.2 Klein is told what to remove (the ticked kinds and the
user's words) and redraws the whole photo without it, with no mask; what it changed (the
difference with the photo) limits the "Cleaned" layer, so the rest keeps the photo's own pixels.
Checked on a real street: cables, poles and lamps went in one pass, the people and their faces
stayed.

For what is hard to name, find it into the cleanup mark, then fill the mark:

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
from ..prompting import klein_text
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
KLEIN_STAGES = ("upload", "edit", "layers")
CHANGE_THRESHOLD = 28  # grey difference over which Klein redrew a pixel (its noise stays under)
CHANGE_FINE = 26  # ... once Klein's colours are matched: a faint 1 px cable is over it, most
# of the texture Klein redraws a little differently (cobbles, facades) is not (18 took 12 %)
CHANGE_GROW = 4  # the change grown by about this many px at the edit size, so it takes edges
MATCH_PARTS = 24  # Klein's colours are matched to the photo's over 1/24 of the long side


class NothingChanged(RuntimeError):
    """Klein left the photo as it was: no layer is added (its readable text: ui_key)."""
    ui_key = "cleanup_nothing_changed"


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


def remove_with_klein(doc, categories, other="", seed=None, engine=None, settings=None,
                      on_progress=None, steps=4):
    """Klein removes the ticked `categories` (vision.clutter) and `other` (the user's words) from
    the whole visible photo; the result goes on a "Cleaned" layer limited to what Klein changed
    (changes), which the user retouches like any mask. NothingChanged (and no layer) when
    Klein changed nothing."""
    things = clutter.removal_things(categories, other)
    text = klein_text.clean_instruction(things, clutter.kept_things(categories))
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    stages = progress.Stages(on_progress, KLEIN_STAGES)
    width, height = doc.width(), doc.height()
    size = plan.klein_size(width, height)
    small = _krita.scaled(mark.photo(doc), *size)
    stages.start("upload")
    with _krita.scratch() as folder:
        name = _krita.upload(engine, small, folder, OPERATION, "canvas")
    graph = wf.klein_edit(wf.Klein(seed=seed, steps=steps), text, size[0], size[1], [name], exact=1)
    edited = _krita.run_image(engine, graph, settings, *size, progress=stages.start("edit"))
    stages.start("layers")
    edited, changed, share = _krita.off_gui(engine, changes, small, edited)
    if not share:
        raise NothingChanged("Klein left the photo as it was: nothing was removed")
    params = {"things": things, "prompt_sent": text, "width": width, "height": height,
              "edit_width": size[0], "edit_height": size[1], "steps": steps,
              "changed_share": round(share, 4)}
    recipe = jobs.build_recipe(OPERATION, ", ".join(things), None, settings, seed, params,
                               model=wf.KLEIN_UNET)
    layer = add_refine_layer(doc, _krita.scaled(edited, width, height),
                             _krita.scaled(changed, width, height), name=LAYER[0],
                             mask_name=LAYER[1])
    return _krita.finish(doc, layer, recipe, [], settings)


def changes(before, after):
    """(after colour-matched to before, Grayscale8 mask, share of the picture) of what Klein
    changed in `before` (same size). Pure work (QImage): it runs off the GUI thread.

    Klein drew the whole sky a little lighter: pasted as it was, the sky where a pole stood showed
    the pole's silhouette. So a first, coarse difference (over CHANGE_THRESHOLD after a light
    blur) says what surely changed; Klein's colours are matched to the photo's around it, from
    what did not change; the matched difference over CHANGE_FINE then takes faint thin cables
    too. The mask is grown by about CHANGE_GROW px and softened."""
    width, height = before.width(), before.height()
    gray = lambda data: nodes.gray_image(data, width, height)  # noqa: E731
    blur = lambda data, by: nodes.gray_bytes(nodes.blurred(gray(data), by))  # noqa: E731
    over = lambda limit: bytes(255 if v > limit else 0 for v in range(256))  # noqa: E731
    coarse = blur(nodes.difference(before, after), 2).translate(over(CHANGE_THRESHOLD))
    if not coarse.count(255):
        return after, gray(bytes(width * height)), 0.0
    grown = blur(coarse, CHANGE_GROW).translate(bytes([0] + [255] * 255))
    matched = colour_matched(before, after, gray(grown.translate(bytes(range(255, -1, -1)))))
    hit = nodes.difference(before, matched).translate(over(CHANGE_FINE))
    count = hit.count(255)
    grown = blur(hit, CHANGE_GROW).translate(bytes([0] + [255] * 255))
    return matched, gray(blur(grown, 2)), count / (width * height)


def colour_matched(before, after, kept):
    """`after` (ARGB32) shifted, around each pixel, by the mean colour difference between
    `before` and `after` where `kept` (Grayscale8: what did not change) is; the overall shift
    where nothing kept is near."""
    width, height = before.width(), before.height()
    scale = max(4, max(width, height) // MATCH_PARTS)
    near_before = nodes._packed(nodes.masked_mean(before, kept, scale), 4)
    near_after = nodes._packed(nodes.masked_mean(after, kept, scale), 4)
    pixels = nodes._packed(after.convertToFormat(QImage.Format_ARGB32), 4)
    weighted = [(i, near_before[i + 3]) for i in range(0, len(pixels), 4 * 64)
                if near_before[i + 3] > 128]
    overall = [round(sum(near_before[i + c] - near_after[i + c] for i, _ in weighted)
                     / len(weighted)) if weighted else 0 for c in range(3)]
    out = bytearray(pixels)
    for i in range(0, len(pixels), 4):
        if near_before[i + 3] > 32:
            shift = (near_before[i] - near_after[i], near_before[i + 1] - near_after[i + 1],
                     near_before[i + 2] - near_after[i + 2])
        else:
            shift = overall
        for c in range(3):
            v = pixels[i + c] + shift[c]
            out[i + c] = 0 if v < 0 else 255 if v > 255 else v
    return QImage(bytes(out), width, height, width * 4, QImage.Format_ARGB32).copy()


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
