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


class ReducesClothing(ValueError):
    ui_key = "error_wardrobe_reduces"

    def __init__(self):
        super().__init__("Wardrobe changes clothes into other clothes; it never removes or reduces "
                         "them")


def find_region(doc, part, engine=None, settings=None, on_progress=None):
    """Everything SAM 3 finds for `part`, as one document-sized Grayscale8 mask."""
    objects = segment.find(doc, part, engine=engine, settings=settings, on_progress=on_progress)
    if not objects:
        raise NoRegion(part)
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
               settings=None, on_progress=None, intensity=3):
    """A new facial expression on the face SAM finds (or the selection); `intensity` 1 (a hint)
    to 5 (exaggerated), 3 the words as they are."""
    return change(doc, EXPRESSION, klein_text.expression_instruction(words, intensity), words,
                  part="face", region=region, room=room, variants=variants, seed=seed,
                  engine=engine, settings=settings, on_progress=on_progress,
                  extra={"intensity": intensity})


def humanize(doc, subject, kind="animal", percent=50, enabled=humanizing.ASPECTS,
             keep=humanizing.TRAITS, region=None, room=None, variants=1, seed=None, engine=None,
             settings=None, on_progress=None):
    """Human traits for the animal or object `subject` (SAM finds it, or the selection): the
    changes up to `percent` among the `enabled` aspects, the animal's `keep` traits kept."""
    instruction = humanizing.instruction(subject, kind, percent, enabled, keep)
    aspects = humanizing.included(percent, kind, enabled)
    result = change(doc, HUMANIZE, instruction, subject, part=subject, region=region, room=room,
                    variants=variants, seed=seed, engine=engine, settings=settings,
                    on_progress=on_progress,
                    extra={"kind": kind, "percent": percent, "aspects": aspects,
                           "keep": [t for t in humanizing.TRAITS if t in keep]
                           if kind == "animal" else []})
    if {"posture", "proportions"} & set(aspects):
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
        region = find_region(doc, part, engine, settings)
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
    Klein's `patch` added, only the pieces that touch the region (not another person's clothes),
    softened like the region."""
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
    for obj in segment._objects(pngs, part, (width, height)):
        found = bytes(nodes.gray_bytes(obj.mask))
        if not any(a > 127 and b > 127 for a, b in zip(found, old)):
            continue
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
