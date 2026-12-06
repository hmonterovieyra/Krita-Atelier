"""Wardrobe, Hair and Expression: FLUX.2 Klein changes one region of a person (the clothes, the
hair, the face) and keeps the rest.

The region is the active selection (a document-sized Grayscale8 mask) or what SAM 3 finds for the
part ("jacket", "hair", "face"), grown by `room` (a share of its long side: a longer hairstyle
needs room). Klein edits a crop centred on it (the same crop and soft edge as Modify) and only the
region is kept, on a new layer with a transparency mask over the untouched photo; with variants,
each one is a layer in a group, the first shown. Wardrobe changes clothes into other clothes: words
that remove or reduce clothing are refused (catalog.looks.reduces_clothing).

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from krita import Selection
from PyQt5.QtGui import QImage, QPainter

from ..catalog import looks as catalog
from ..comfyui import workflows as wf
from ..prompting import klein_text
from ..vision import segment
from ..workbench import humanize as humanizing
from ..workbench import nodes
from ..workbench.compose import add_refine_layer
from . import _krita, jobs, judge, mark, masked, plan, progress
from .background import _selection
from .klein_edit import _entries, _params, _references, _run, _upload_references

WARDROBE, HAIR, EXPRESSION, HUMANIZE = "wardrobe", "hair", "expression", "humanize"
LAYERS = {WARDROBE: ("New clothes", "New clothes area"),
          HAIR: ("New hair", "New hair area"),
          EXPRESSION: ("New expression", "New expression area"),
          HUMANIZE: ("Humanized", "Humanized area")}
GROUPS = {WARDROBE: "Atelier wardrobe variants", HAIR: "Atelier hair variants",
          EXPRESSION: "Atelier expression variants", HUMANIZE: "Atelier humanize variants"}
# default room around the region; Humanize keeps it small so the subject fills Klein's crop
# (with 0.3 a real cat hardly changed below 100 %, with 0.1 it did, 2026-12-04)
ROOM = {WARDROBE: 0.05, HAIR: 0.15, EXPRESSION: 0.0, HUMANIZE: 0.1}
# context around the region in Klein's crop: the usual half of its long side made Klein see the
# whole photo with a small cat in it, and the cat hardly changed; a tight crop changed it step by
# step (checked on real images, 2026-12-04)
CONTEXT = {HUMANIZE: 0.08}
# where the new part is searched for in Klein's result and added to the region's mask: new clothes
# or a new hairstyle are often longer or wider than the old ones, and the old outline cut them
# with a hard edge (seen on real photos, 2026-12-04)
GROWS = {WARDROBE, HAIR}
# a piece found in Klein's result is the person's own when at least this share of the smaller of
# it and the region overlap: a neighbour's jacket that only touched the region was added before
# (two people side by side, 2026-12-04)
OVERLAP = 0.5
# the operations that change one person, animal or object among several: strokes on the "who"
# mark pick them
WHO = {WARDROBE, HAIR, EXPRESSION, HUMANIZE}
# the shape changes (standing upright, human proportions): only the kept traits and colours
# still tell it is the same animal or object
SHAPE_CHANGED = "humanize_shape_changed"
MAX_VARIANTS = 4
STEPS = 4
STAGES = ("region", "upload", "edit", "layers")


class NoRegion(ValueError):
    ui_key = "error_look_no_region"

    def __init__(self, part):
        super().__init__(f"the {part} was not found: select it or describe it differently")


class NotMarked(ValueError):
    ui_key = "error_look_not_marked"

    def __init__(self, part):
        super().__init__(f"the mark touches no {part}: paint it on the one to change, or clear "
                         "it to change them all")


class WholeImage(ValueError):
    ui_key = "error_look_whole_image"

    def __init__(self, part):
        super().__init__(f"what was found for the {part} covers almost the whole picture: select "
                         "it and try again")


WHOLE = 0.9  # a find covering more of the picture than this is SAM 3 taking all of it (a "dress")


def _covers(mask_bytes):
    """The share of the picture a Grayscale8 mask covers, 0 to 1."""
    return mask_bytes.translate(_ON).count(1) / max(1, len(mask_bytes))


_ON = bytes(1 if v > 127 else 0 for v in range(256))


class ReducesClothing(ValueError):
    ui_key = "error_wardrobe_reduces"

    def __init__(self):
        super().__init__("Wardrobe changes clothes into other clothes; it never removes or reduces "
                         "them")


def who_marked(doc):
    """The "who" mark's painted pixels as a document-sized bytes mask (non-zero where painted),
    or None: it says which person to change, never what to change."""
    painted = mark._painted(doc, "who")
    if painted is None:
        return None
    alpha, x, y, width, height = painted
    doc_w, doc_h = doc.width(), doc.height()
    out = bytearray(doc_w * doc_h)
    for row in range(max(0, -y), min(height, doc_h - y)):
        line = alpha[row * width:(row + 1) * width]
        start, end = max(0, -x), min(width, doc_w - x)
        if start < end:
            offset = (y + row) * doc_w + x
            out[offset + start:offset + end] = line[start:end]
    return bytes(out)


POINTED_MARGIN = 0.35  # context around a stroke for the vision model, a share of the short side
POINTED_SIDE = 768  # long side of each picture the vision model names


def _png(image):
    from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def subject_pngs(doc, selection=None):
    """[(png, pointer)] for the local vision model to name what Humanize changes when its word is
    left empty: the selection as one picture with a green outline ("outline"; it wins, as in the
    job), else one picture per thing the "who" mark's strokes point at, the photo around it with
    the stroke drawn in green ("stroke"); [] with neither."""
    from PyQt5.QtGui import QColor
    from .klein_edit import OUTLINE_RGB, marked_png
    if selection is not None and selection.width() > 0 and selection.height() > 0:
        return [(marked_png(doc, selection, max_side=POINTED_SIDE), "outline")]
    near = who_marked(doc)
    if near is None:
        return []
    from ..workbench import strokes
    width, height = doc.width(), doc.height()
    photo = mark.photo(doc).convertToFormat(QImage.Format_ARGB32)
    whole_mask = QImage(near, width, height, width, QImage.Format_Grayscale8)
    margin = round(POINTED_MARGIN * min(width, height))
    pictures = []
    for box in strokes.stroke_boxes(near, width, height):
        x, y, w, h = plan.crop_box(box, width, height, margin_ratio=0.5, min_margin=margin)
        crop = photo.copy(x, y, w, h)
        stroke = QImage(w, h, QImage.Format_ARGB32)
        stroke.fill(QColor(*OUTLINE_RGB))
        stroke.setAlphaChannel(whole_mask.copy(x, y, w, h))
        painter = QPainter(crop)
        painter.drawImage(0, 0, stroke)
        painter.end()
        if max(w, h) > POINTED_SIDE:
            crop = _krita.scaled(crop, *plan.fit_long_side(w, h, POINTED_SIDE))
        pictures.append((_png(crop), "stroke"))
    return pictures


def find_region(doc, part, engine=None, settings=None, on_progress=None, near=None):
    """Everything SAM 3 finds for `part`, as one document-sized Grayscale8 mask; with `near` (a
    document-sized bytes mask, the "who" mark), only what it touches."""
    objects = segment.find(doc, part, engine=engine, settings=settings, on_progress=on_progress)
    if not objects:
        raise NoRegion(part)
    if near is None:  # a find the user marked is the subject, even a close-up filling the picture
        objects = [obj for obj in objects if _covers(bytes(nodes.gray_bytes(obj.mask))) <= WHOLE]
        if not objects:
            raise WholeImage(part)
    if near is not None:
        objects = [obj for obj in objects
                   if any(a > 127 and b for a, b in zip(bytes(nodes.gray_bytes(obj.mask)), near))]
        if not objects:
            raise NotMarked(part)
    if len(objects) == 1:
        return bytes(nodes.gray_bytes(objects[0].mask))
    union = objects[0].mask.convertToFormat(QImage.Format_RGB32)
    painter = QPainter(union)
    painter.setCompositionMode(QPainter.CompositionMode_Lighten)
    for obj in objects[1:]:
        painter.drawImage(0, 0, obj.mask.convertToFormat(QImage.Format_RGB32))
    painter.end()
    return bytes(nodes.gray_bytes(union))


def _mask_bytes(mask):
    if isinstance(mask, (bytes, bytearray)):
        return bytes(mask)
    return bytes(nodes.gray_bytes(mask))


def wardrobe(doc, words, garment="clothes", reference=None, region=None, room=None, variants=1,
             seed=None, engine=None, settings=None, on_progress=None):
    """New clothes: `words` and/or a garment photo (`reference`, image 2) on the `garment` SAM finds
    (or the selection, `region`)."""
    if catalog.reduces_clothing(words):
        raise ReducesClothing()
    instruction = klein_text.wardrobe_instruction(words, reference=bool(reference),
                                                  garment=garment)
    return change(doc, WARDROBE, instruction, words, part=garment, region=region, room=room,
                  references=[reference] if reference else (), variants=variants, seed=seed,
                  engine=engine, settings=settings, on_progress=on_progress)


def hair(doc, words, region=None, room=None, variants=1, seed=None, engine=None, settings=None,
         on_progress=None):
    """A new hairstyle or colour on the hair SAM finds (or the selection), with room around it."""
    return change(doc, HAIR, klein_text.hair_instruction(words), words, part="hair", region=region,
                  room=room, variants=variants, seed=seed, engine=engine, settings=settings,
                  on_progress=on_progress)


def expression(doc, words, region=None, room=None, variants=1, seed=None, engine=None,
               settings=None, on_progress=None, intensity=3, extra=""):
    """A new facial expression on the face SAM finds (or the selection): the emotion `words`,
    `intensity` 1 (a hint) to 5 (exaggerated), 3 the words as they are; `extra` (what the eyes
    or the mouth do, the user's words) as it is."""
    instruction = klein_text.expression_instruction(words, intensity, extra)
    said = "; ".join(part for part in (words, extra) if part)
    return change(doc, EXPRESSION, instruction, said, part="face", region=region, room=room,
                  variants=variants, seed=seed, engine=engine, settings=settings,
                  on_progress=on_progress, extra={"intensity": intensity, "also": extra})


def humanize(doc, subject, kind="animal", strength=50, enabled=humanizing.DEFAULT_ASPECTS,
             keep=humanizing.TRAITS, medium=None, region=None, room=None, variants=1, seed=None,
             engine=None, settings=None, on_progress=None):
    """The `enabled` human traits for the animal or object `subject` (SAM finds it, or the
    selection) at `strength` (1 to 100 %, or a {trait: strength} of its own), the animal's `keep` traits kept, in the picture's
    `medium` (a humanize.Medium, None when unknown)."""
    instruction = humanizing.instruction(subject, kind, strength, enabled, keep, medium)
    each = humanizing.strengths(strength, kind, enabled)
    aspects = list(each)
    result = change(doc, HUMANIZE, instruction, subject, part=subject, region=region, room=room,
                    variants=variants, seed=seed, engine=engine, settings=settings,
                    on_progress=on_progress,
                    extra={"kind": kind, "strengths": each,
                           "level": humanizing.LEVELS[max(map(humanizing.level,
                                                              each.values())) - 1],
                           "aspects": aspects,
                           "keep": [t for t in humanizing.TRAITS if t in keep]
                           if kind == "animal" else [],
                           "medium": None if medium is None else
                           {"photo": medium.photo, "words": medium.words}})
    if humanizing.changes_shape(kind, each):
        result.warnings.append(SHAPE_CHANGED)
    return result


def change(doc, operation, instruction, words, part, region=None, room=None, references=(),
           variants=1, seed=None, engine=None, settings=None, on_progress=None, extra=None):
    """Klein follows `instruction` inside the region (the selection's mask, else SAM's `part`)."""
    if not 1 <= int(variants) <= MAX_VARIANTS:
        raise ValueError(f"variants must be 1 to {MAX_VARIANTS}, got {variants!r}")
    room = ROOM[operation] if room is None else float(room)
    if not 0 <= room <= 1:
        raise ValueError(f"room must be 0 to 1, got {room!r}")
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    refs, warnings = _references(references)
    stages = progress.Stages(on_progress, STAGES)
    stages.start("region")
    found = None
    if region is None:
        found = part
        near = who_marked(doc) if operation in WHO else None  # read while it is shown
        with mark.hidden_marks(doc, None):  # the marks never reach SAM
            try:
                region = find_region(doc, part, engine, settings, near=near)
            except NotMarked as exc:
                if operation == HUMANIZE:  # the message names the animal or object, not a person
                    exc.ui_key = "error_humanize_not_marked"
                raise
    width, height = doc.width(), doc.height()
    selection = _selection(_mask_bytes(region), width, height)
    masked.check_selection(selection, f"{operation} needs the {part}: select it first")
    if room:
        px = max(1, round(room * max(selection.width(), selection.height())))
        selection.grow(px, px)
        whole = Selection()  # never past the document's edges
        whole.select(0, 0, width, height, 255)
        selection.intersect(whole)
    bbox, crop, grow, feather, mask = masked.marked_region(doc, selection, "modify",
                                                           CONTEXT.get(operation, 0.5))
    cx, cy, cw, ch = crop
    size = plan.klein_size(cw, ch)
    layer_name, mask_name = LAYERS[operation]
    with mark.hidden_marks(doc, None):
        stages.start("upload")
        with _krita.scratch() as folder:
            original = _krita.projection(doc).copy(*crop)
            crop_image = _krita.scaled(original, *size)
            names = [_krita.upload(engine, crop_image, folder, operation, "image")]
    uploaded = _upload_references(engine, refs, operation)
    seeds = [seed + i for i in range(int(variants))]
    patches = []
    for i, each in enumerate(seeds):
        patches.append(_run(engine, settings, each, STEPS, instruction, size, names + uploaded,
                            (cw, ch), stages.start("edit") if i == 0 else None))
    masks, added = [mask] * len(patches), None
    if operation in GROWS:
        grown = [_with_new_part(engine, settings, patch, mask, part, feather) for patch in patches]
        masks, added = [m for m, _ in grown], max(n for _, n in grown)
    scores = None
    if len(patches) > 1:
        ranked = judge.rank(engine, settings, original, patches, mask, operation)
        if ranked is None:
            warnings = list(warnings) + [judge.MISSING]
        else:
            patches = [patches[i] for i, _ in ranked]
            masks = [masks[i] for i, _ in ranked]
            seeds = [seeds[i] for i, _ in ranked]
            scores = [score for _, score in ranked]
    stages.start("layers")
    layers = _layers(doc, operation, patches, masks, cx, cy, layer_name, mask_name, scores)
    params = _params(width, height, size, STEPS, instruction=instruction, region=list(bbox),
                     context=CONTEXT.get(operation, 0.5),
                     crop=list(crop), grow=grow, feather=feather, room=room, found=found,
                     variants=len(seeds), seeds=seeds)
    if scores is not None:
        params["scores"] = scores
    if added is not None:
        params["new_part"] = added
    params.update(extra or {})
    recipe = jobs.build_recipe(operation, words, None, settings, seed, params,
                               _entries(refs, uploaded), model=wf.KLEIN_UNET)
    return _krita.finish(doc, layers[0], recipe, warnings, settings)


def _with_new_part(engine, settings, patch, mask, part, feather):
    """(mask, pixels added): `mask` (the crop's grey region) with what SAM 3 finds for `part` in
    Klein's `patch` added, only the pieces mostly over the region (OVERLAP of the smaller of the
    two), not the clothes of a person next to it; softened like the region."""
    from PyQt5.QtCore import QByteArray
    width, height = patch.width(), patch.height()
    with _krita.scratch() as folder:
        name, _size = segment.upload_canvas(engine, patch, folder, "looks_new_part")
    pngs = segment.masks_or_none(engine, wf.sam3_detect(name, text=part), settings.timeout)
    old = bytes(nodes.gray_bytes(mask))
    union = mask.convertToFormat(QImage.Format_RGB32)
    painter = QPainter(union)
    painter.setCompositionMode(QPainter.CompositionMode_Lighten)
    added = False
    region_area = sum(1 for b in old if b > 127)
    for obj in segment._objects(pngs, part, (width, height)):
        found = bytes(nodes.gray_bytes(obj.mask))
        overlap = sum(1 for a, b in zip(found, old) if a > 127 and b > 127)
        area = sum(1 for a in found if a > 127)
        if not overlap or overlap < OVERLAP * min(area, region_area):
            continue  # another person's garment next to the region only grazes it
        soft = obj.mask
        if feather:
            sel = Selection()
            sel.setPixelData(QByteArray(found), 0, 0, width, height)
            sel.feather(feather)
            soft = nodes.gray_image(sel.pixelData(0, 0, width, height), width, height)
        painter.drawImage(0, 0, soft.convertToFormat(QImage.Format_RGB32))
        added = True
    painter.end()
    if not added:
        return mask, 0
    grown = union.convertToFormat(QImage.Format_Grayscale8)
    new = bytes(nodes.gray_bytes(grown))
    return grown, sum(1 for a, b in zip(new, old) if a > 127 >= b)


def _layers(doc, operation, patches, masks, x, y, name, mask_name, scores=None):
    """One layer, or a group of numbered variants with only the first shown, each with its own
    mask; with the quality judge's `scores` (best first), each name ends with its score."""
    if len(patches) == 1:
        return [add_refine_layer(doc, patches[0], masks[0], x=x, y=y, name=name,
                                 mask_name=mask_name)]
    root = doc.rootNode()
    existing = root.childNodes()
    group = nodes.add_group(doc, root, GROUPS[operation], above=existing[-1] if existing else None)
    layers = []
    for i, patch in enumerate(patches, 1):
        label = f"{name} {i}" + (f" ({scores[i - 1]})" if scores is not None else "")
        layer = add_refine_layer(doc, patch, masks[i - 1], x=x, y=y, name=label,
                                 mask_name=f"{mask_name} {i}", parent=group)
        layer.setVisible(i == 1)
        layers.append(layer)
    return layers
