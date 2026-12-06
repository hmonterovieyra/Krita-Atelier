"""The FLUX.2 Klein versions of the operations: create, edit the canvas, edit a marked area,
repaint with painters and styles, and change a face.

An alternative chosen per tab next to the SDXL operations, never a replacement: each function
adds new layers like its SDXL counterpart and saves a recipe whose model is Klein. Requires Krita
and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtGui import QImage, QPainter

from ..catalog import paintings
from ..comfyui import workflows as wf
from ..prompting import klein_text
from ..workbench import nodes
from ..workbench.compose import add_refine_layer
from . import _krita, jobs, mark, masked, plan, progress
from .technique_mix import EmptyCanvasError, MixResult, _opacity, _visible_canvas, layer_name
from .technique_mix import style_prompt

LAYER_NAME = "Edited"
OPERATION = "edit"
MAX_REFERENCES = 3  # Klein reads the canvas plus up to three references at 6 GB
REFERENCES_LIMITED = "references_limited"  # warning: only the first MAX_REFERENCES were used
STAGES = ("upload", "edit", "layers")
MARKED_LAYERS = {"remove": ("Removed object", "Removed area"),
                 "replace": ("Replaced object", "Replaced area"),
                 "modify": ("Modified area", "Modified area mask"),
                 "add": ("Added object", "Added object area"),
                 "integrate": ("Integrated object", "Integrated object area")}


def _references(references):
    refs = jobs.normalize_references(references)
    warnings = [REFERENCES_LIMITED] if len(refs) > MAX_REFERENCES else []
    return refs[:MAX_REFERENCES], warnings


def _upload_references(engine, refs, operation):
    return [engine.upload(path, _krita.unique_name(operation, "reference", path)) for path, _ in refs]


def _entries(refs, uploaded):
    return [{"path": path, "weight": weight, "uploaded": name}
            for (path, weight), name in zip(refs, uploaded)]


def _params(width, height, size, steps, **extra):
    return dict({"width": width, "height": height, "edit_width": size[0], "edit_height": size[1],
                 "steps": steps, "text_encoder": wf.KLEIN_TEXT_ENCODER, "vae": wf.KLEIN_VAE},
                **extra)


def _not_blank(image):
    probe = _krita.scaled(image, 64, 64).convertToFormat(QImage.Format_RGBA8888)
    if plan.canvas_is_blank(nodes._packed(probe, 4)):
        raise EmptyCanvasError("the canvas is empty: generate or open an image before editing it")


def _run(engine, settings, seed, steps, text, size, images, out_size, stage, loras=(), exact=1,
         erase=None):
    """Klein's result at `out_size`; the first `exact` images are the picture being edited,
    uploaded at `size` (wf.klein_edit encodes them as they are, so the result lines up); `erase`
    is an uploaded mask of the part of the first image to erase before Klein sees it."""
    graph = wf.klein_edit(wf.Klein(seed=seed, steps=steps, loras=tuple(loras)), text, size[0],
                          size[1], images, exact=exact, erase=erase)
    return _krita.run_image(engine, graph, settings, *out_size, progress=stage)


def generate(doc, prompt, phrases=(), references=(), seed=None, engine=None, settings=None,
             on_progress=None, steps=4, layer_name_=None):
    """Text to image at the document size (about one megapixel, scaled back), guided by up to
    three reference images; `phrases` (the chosen painters and styles) follow the prompt."""
    text = klein_text.create_prompt(prompt, phrases)
    refs, warnings = _references(references)
    stages = progress.Stages(on_progress, STAGES)
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    width, height = doc.width(), doc.height()
    size = plan.klein_size(width, height)
    stages.start("upload")
    uploaded = _upload_references(engine, refs, "generate")
    image = _run(engine, settings, seed, steps, text, size, uploaded, (width, height),
                 stages.start("edit"), exact=0)  # references only: nothing to line up
    stages.start("layers")
    layer = _krita.add_top_layer(doc, layer_name_ or "Generated", image)
    recipe = jobs.build_recipe("generate", prompt, None, settings, seed,
                               _params(width, height, size, steps, prompt_sent=text),
                               _entries(refs, uploaded), model=wf.KLEIN_UNET)
    return _krita.finish(doc, layer, recipe, warnings, settings)


def edit(doc, instruction, references=(), seed=None, engine=None, settings=None, on_progress=None,
         steps=4, strength=1.0):
    """Klein edits the visible canvas following `instruction` (any language: Klein's text encoder
    reads it). `references`: paths or (path, weight); weights are kept in the recipe only, Klein
    has none. The result, at the document size, goes on a new top layer. `strength` (0 < s <= 1)
    is how much Klein changes: through the keep LoRA when installed (the layer stays opaque for
    the fine tuning in Krita), else the layer's opacity."""
    text = " ".join(str(instruction).split())
    if not text:
        raise ValueError("editing needs an instruction")
    refs, warnings = _references(references)
    stages = progress.Stages(on_progress, STAGES)
    engine, settings = _krita.defaults(engine, settings)
    keep = _keep(engine, strength)
    seed = jobs.resolve_seed(seed)
    width, height = doc.width(), doc.height()
    size = plan.klein_size(width, height)
    canvas = _visible_canvas(doc)
    _not_blank(canvas)

    stages.start("upload")
    with _krita.scratch() as folder:
        canvas_name = _krita.upload(engine, _krita.scaled(canvas, *size), folder, OPERATION, "canvas")
    uploaded = _upload_references(engine, refs, OPERATION)
    image = _run(engine, settings, seed, steps, text, size, [canvas_name] + uploaded,
                 (width, height), stages.start("edit"),
                 loras=((wf.KEEP_LORA, keep),) if keep else ())

    stages.start("layers")
    layer = _krita.add_top_layer(doc, LAYER_NAME, image)
    _soften(layer, strength, keep)
    recipe = jobs.build_recipe(OPERATION, text, None, settings, seed,
                               _params(width, height, size, steps,
                                       **_strength_params(strength, keep)),
                               _entries(refs, uploaded),
                               model=wf.KLEIN_UNET)
    return _krita.finish(doc, layer, recipe, warnings, settings)


def edit_marked(doc, selection, kind, text="", references=(), seed=None, engine=None,
                settings=None, on_progress=None, steps=4, instruction=None, extra_params=None,
                fill=False, light_from=None, strength=1.0):
    """Remove, replace, modify or add (`kind`) inside a mark or selection: the same crop and the
    same softened mask as the SDXL operations. Klein edits the crop, which is centred on
    the mark, from a plain instruction naming the thing (`text`: what to remove, what to put
    instead, the change, what to add); it ignores a mark drawn on a second image, so the mask is
    what limits the change: only the masked area is kept, on a new layer with a transparency
    mask. The mark is consumed like in SDXL. `instruction` replaces the one built from `text`
    (Integrate's); `extra_params` go into the recipe. With `fill` the removed thing is not named:
    the mark is covered by a flat grey patch before upload and Klein fills it with the background,
    or with `text` when given (what goes there). When nothing is named and erase-v1 is installed
    (can_erase), the photo goes as it is with the mark as a second image; else, with fal's
    object-remove LoRA, a red box frames the mark instead of the patch (_boxed). Add takes
    `light_from` (where the light comes from, as the photo is seen; Add object's Light from).
    `strength` (0 < s <= 1) is how much Klein changes, as in edit (Modify and Integrate)."""
    masked.check_selection(selection, f"{kind} needs a brush mark or a selection around the area")
    engine, settings = _krita.defaults(engine, settings)
    unnamed = fill and not text.strip()
    installed = _loras(engine) if unnamed else []
    erased = wf.ERASE_LORA in installed
    boxed = not erased and wf.REMOVE_LORA in installed
    loras = ((wf.ERASE_LORA, wf.ERASE_LORA_STRENGTH),) if erased else \
        ((wf.REMOVE_LORA, wf.REMOVE_LORA_STRENGTH),) if boxed else ()
    keep = _keep(engine, strength)
    loras += ((wf.KEEP_LORA, keep),) if keep else ()
    if erased:
        instruction = klein_text.ERASE_MASKED
    elif boxed:
        instruction = klein_text.REMOVE_HIGHLIGHTED
    elif fill:
        instruction = klein_text.fill_instruction(text)
    refs, warnings = _references(references)
    stages = progress.Stages(on_progress, STAGES)
    seed = jobs.resolve_seed(seed)
    bbox, crop, grow, feather, mask = masked.marked_region(doc, selection, kind)
    share = min(1.0, bbox[3] / crop[3]) if kind == "add" else None  # the mark's height for Klein
    instruction = instruction or klein_text.marked_instruction(kind, text, light_from=light_from,
                                                               height_share=share)
    cx, cy, cw, ch = crop
    size = plan.klein_size(cw, ch)
    layer_name_, mask_name = MARKED_LAYERS[kind]

    with mark.hidden_marks(doc, kind):
        stages.start("upload")
        with _krita.scratch() as folder:
            region = _krita.projection(doc).copy(*crop)
            sent = region
            if boxed:
                sent = _boxed(_krita.scaled(region, *size),
                              [round(v * f) for v, f in zip(
                                  (bbox[0] - cx, bbox[1] - cy, bbox[2], bbox[3]),
                                  (size[0] / cw, size[1] / ch) * 2)])
            elif fill and not erased:
                sent = _krita.scaled(_patched(region, mask), *size)
            else:
                sent = _krita.scaled(region, *size)
            names = [_krita.upload(engine, sent, folder, kind, "image")]
            if erased:  # white where to erase, as erase-v1 was trained
                names.append(_krita.upload(engine, _krita.scaled(mask, *size), folder, kind,
                                           "mask"))
        uploaded = _upload_references(engine, refs, kind)
        patch = _run(engine, settings, seed, steps, instruction, size, names + uploaded, (cw, ch),
                     stages.start("edit"), loras, exact=len(names))
        stages.start("layers")
        if kind == "add":  # only what Klein added: the object whole and its shadow, like SDXL
            mask = _added(engine, settings, region, patch, mask)
        layer = add_refine_layer(doc, patch, mask, x=cx, y=cy, name=layer_name_,
                                 mask_name=mask_name)
        _soften(layer, strength, keep)
    mark.consume(doc, kind, selection)
    recipe = jobs.build_recipe(
        kind, text, None, settings, seed,
        _params(doc.width(), doc.height(), size, steps, instruction=instruction,
                selection=list(bbox), crop=list(crop), grow=grow, feather=feather,
                **dict(extra_params or {}, **({"fill": True} if fill else {}),
                       **({"remover": "lora"} if boxed else {}),
                       **({"remover": "erase"} if erased else {}),
                       **({"kept": "added"} if kind == "add" else {}),
                       **({"light_from": light_from} if light_from else {}),
                       **_strength_params(strength, keep))),
        _entries(refs, uploaded), model=wf.KLEIN_UNET)
    return _krita.finish(doc, layer, recipe, warnings, settings)


LIMBS = "limbs"
LIMBS_LAYERS = ("Fixed limbs", "Fixed limbs area")


def fix_limbs(doc, selection, text, seed=None, engine=None, settings=None, on_progress=None,
              steps=4):
    """Redraw a badly made arm, leg or hand inside a mark or selection. The mark is erased first
    with the inpaint model (MAT) and Klein draws the limb anew from `text`, how it should be
    (klein_text.limbs_instruction): editing the deformed limb kept it, and the skeleton DWPose
    reads fails on such bodies (checked on real images, 2026-12-04). The same crop, softened mask
    and new layer as the other marked operations; the mark is consumed."""
    masked.check_selection(selection, "fix limbs needs a brush mark or a selection on the limb")
    instruction = klein_text.limbs_instruction(text)
    engine, settings = _krita.defaults(engine, settings)
    stages = progress.Stages(on_progress, STAGES)
    seed = jobs.resolve_seed(seed)
    bbox, crop, grow, feather, mask = masked.marked_region(doc, selection, LIMBS)
    cx, cy, cw, ch = crop
    size = plan.klein_size(cw, ch)
    with mark.hidden_marks(doc, LIMBS):
        stages.start("upload")
        with _krita.scratch() as folder:
            region = _krita.projection(doc).copy(*crop)
            image = _krita.upload(engine, _krita.scaled(region, *size), folder, LIMBS, "image")
            hole = _krita.upload(engine, _krita.engine_mask(_krita.scaled(mask, *size)), folder,
                                 LIMBS, "mask")
        patch = _run(engine, settings, seed, steps, instruction, size, [image], (cw, ch),
                     stages.start("edit"), erase=hole)
        stages.start("layers")
        layer = add_refine_layer(doc, patch, mask, x=cx, y=cy, name=LIMBS_LAYERS[0],
                                 mask_name=LIMBS_LAYERS[1])
    mark.consume(doc, LIMBS, selection)
    recipe = jobs.build_recipe(
        LIMBS, text, None, settings, seed,
        _params(doc.width(), doc.height(), size, steps, instruction=instruction,
                selection=list(bbox), crop=list(crop), grow=grow, feather=feather,
                erased_with=wf.MAT_MODEL),
        [], model=wf.KLEIN_UNET)
    return _krita.finish(doc, layer, recipe, [], settings)


def _added(engine, settings, region, patch, mark_mask):
    """The layer mask of what Klein added to the crop: its change from the original (blurred, so
    the one-pixel shift of a full re-render does not count) connected to the mark, which is the
    object and its shadow; SAM's mask of the object inside that change's box puts back the thin
    parts the change misses (legs on a road of the same grey). Klein shifts the colours of the
    whole crop a little: keeping its repaint only where the mark is left a visible halo, and an
    object larger than the mark was cut by it."""
    from ..vision import segment
    w, h = region.width(), region.height()
    change = nodes.gray_image(nodes.difference(region, patch), w, h)
    change = nodes.gray_bytes(nodes.blurred(change, plan.ADD_CHANGE_SCALE)).translate(
        plan.ADD_CHANGE_LEVELS)
    gw, gh = plan.fit_long_side(w, h, plan.ADD_GRID_SIDE) if max(w, h) > plan.ADD_GRID_SIDE \
        else (w, h)
    small = lambda data: nodes.gray_bytes(  # noqa: E731
        _krita.scaled(nodes.gray_image(data, w, h), gw, gh)).translate(plan.ADD_CHANGE_LEVELS)
    kept = plan.touching(small(change), small(nodes.gray_bytes(mark_mask)), gw, gh)
    kept = nodes.gray_bytes(_krita.scaled(nodes.gray_image(kept, gw, gh), w, h))
    kept = bytes(map(min, kept, change))  # back at full size: the change itself, not the grid
    added = nodes.gray_image(kept, w, h)
    box = segment.mask_bbox(added)
    if box is None:
        raise ValueError("FLUX.2 Klein added nothing where the mark is; try another seed or "
                         "describe the object differently")
    with _krita.scratch() as folder:
        name, (sw, sh) = segment.upload_canvas(engine, patch, folder, "add")
    sx, sy = sw / w, sh / h
    scaled_box = (round(box[0] * sx), round(box[1] * sy), max(1, round(box[2] * sx)),
                  max(1, round(box[3] * sy)))
    graph = wf.sam3_detect(name, boxes=[scaled_box], individual_masks=False,
                           prefix="atelier_klein_add")
    for obj in segment._objects(segment.masks_or_none(engine, graph, settings.timeout), "object",
                                (w, h)):
        added = nodes.gray_image(bytes(map(max, nodes.gray_bytes(added),
                                           nodes.gray_bytes(obj.mask))), w, h)
    edge = nodes.gray_bytes(nodes.blurred(added, plan.ADD_EDGE_SCALE)).translate(
        plan.ADD_EDGE_LEVELS)  # a little room around it, then a soft edge
    return nodes.blurred(nodes.gray_image(edge, w, h), plan.ADD_EDGE_SCALE).convertToFormat(
        QImage.Format_Grayscale8)


def _loras(engine):
    """The LoRAs the server lists ([] for an engine that cannot say)."""
    listing = getattr(engine, "loras", None)
    try:
        return listing() if listing is not None else []
    except Exception:  # noqa: BLE001 - no listing: the patch is used, as before
        return []


def can_erase(engine):
    """Whether erase-v1 is installed: Remove with nothing named then erases the mark with Klein
    (else Clean up's MAT or LaMa fills it)."""
    return wf.ERASE_LORA in _loras(engine)


BOX_RGB = (255, 0, 0)  # the object-remove LoRA's highlight


def _boxed(image, box):
    """`image` (the scaled crop) with a red box drawn just outside `box` (x, y, w, h in its
    pixels), as the object-remove LoRA was trained."""
    from PyQt5.QtGui import QColor, QPen
    width = max(3, round(max(image.width(), image.height()) / 170))
    out = image.convertToFormat(QImage.Format_ARGB32)
    painter = QPainter(out)
    painter.setPen(QPen(QColor(*BOX_RGB), width))
    x, y, w, h = box
    painter.drawRect(x - width, y - width, w + 2 * width, h + 2 * width)
    painter.end()
    return out


def _patched(region, mask):
    """The crop with the mark (`mask` >= 128, same size) covered by the flat grey patch."""
    width, height = region.width(), region.height()
    rgba = nodes._packed(region.convertToFormat(QImage.Format_RGBA8888), 4)
    gray = nodes._packed(mask.convertToFormat(QImage.Format_Grayscale8), 1)
    data = plan.patch_pixels(rgba, gray)
    return QImage(data, width, height, width * 4, QImage.Format_RGBA8888).copy()


GROUP_NAME = "Klein techniques"


def keep_weight(strength):
    """The keep LoRA's weight for a style strength (0 < s <= 1): 1 - s, None at full strength
    (the words alone paint the whole style)."""
    weight = round(1 - strength, 2)
    return weight or None


def _keep(engine, strength):
    """The keep LoRA's weight for `strength` when the server has it installed, else None (the
    caller then shows the result at the strength's opacity)."""
    if not 0 < strength <= 1:
        raise ValueError(f"strength must be 0 < s <= 1, got {strength}")
    weight = keep_weight(strength)
    return weight if weight and wf.KEEP_LORA in _loras(engine) else None


def _soften(layer, strength, keep):
    """Without the keep LoRA a strength below 1 is the result layer's opacity."""
    if strength < 1 and keep is None:
        nodes.style(layer, opacity=_opacity(strength))


def _strength_params(strength, keep):
    return {"strength": strength, "keep_lora": keep} if strength < 1 else {}


def mix(doc, choices, description="", masks=None, references=(), seed=None, engine=None,
        settings=None, on_progress=None, lang="en", steps=4, strength=1.0, use_paintings=True):
    """Repaint the visible canvas once per technique (its catalog phrase as a Klein instruction),
    one "Technique: …" layer each, mixed at their weights and limited to their region like the
    SDXL mix; returns a MixResult. Klein's distilled model cannot repaint part way (a partial
    denoise gives back the photo), so `strength` (0 < s <= 1) is said through the keep LoRA when
    it is installed: Klein keeps 1 - s of the canvas and paints a whole picture, at full opacity
    for the fine tuning in Krita. Without it, `strength` is how much of the repaint shows over
    the canvas: below 1 the layers go in a "Klein techniques" group at that opacity. With `use_paintings`, a public-domain painter shipped in
    catalog.paintings is painted from a detail of their real painting, read as image 2; the
    references follow it."""
    if not 0 < strength <= 1:
        raise ValueError(f"strength must be 0 < s <= 1, got {strength}")
    choices = list(choices)
    if not choices:
        raise ValueError("technique mixing needs at least one technique")
    names = [layer_name(choice.technique, lang) for choice in choices]
    opacities = plan.layer_opacities([choice.weight for choice in choices])
    masks = masks or {}
    for choice in choices:
        if choice.region and choice.region not in masks:
            raise KeyError(f"no mask for region {choice.region!r}")
    refs, warnings = _references(references)
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    width, height = doc.width(), doc.height()
    size = plan.klein_size(width, height)
    canvas = _visible_canvas(doc)
    _not_blank(canvas)
    count = len(choices) + 1

    def report(index, value=None, maximum=None):
        if on_progress is not None:
            on_progress(progress.ProgressEvent("generate", index, count, value, maximum))

    with _krita.scratch() as folder:
        canvas_name = _krita.upload(engine, _krita.scaled(canvas, *size), folder, "mix", "canvas")
    uploaded = _upload_references(engine, refs, "mix")
    layers, per_choice, group = [], [], None
    keep = _keep(engine, strength)
    loras = ((wf.KEEP_LORA, keep),) if keep else ()
    if strength < 1 and keep is None:
        existing = doc.rootNode().childNodes()
        group = nodes.add_group(doc, doc.rootNode(), GROUP_NAME,
                                above=existing[-1] if existing else None)
        nodes.style(group, opacity=_opacity(strength))
    for index, choice in enumerate(choices):
        report(index)
        work = paintings.for_technique(choice.technique) if use_paintings else None
        images = [canvas_name] + uploaded
        if work is None:
            instruction = klein_text.style_instruction(style_prompt(choice.technique), description)
        else:
            detail = engine.upload(paintings.patch_path(work),
                                   _krita.unique_name("mix", "painting", work.patch))
            images = [canvas_name, detail] + uploaded[:MAX_REFERENCES - 1]
            if len(uploaded) > MAX_REFERENCES - 1 and REFERENCES_LIMITED not in warnings:
                warnings.append(REFERENCES_LIMITED)  # the painting took one reference's place
            instruction = klein_text.painting_instruction(style_prompt(choice.technique),
                                                          description)
        steps_cb = (lambda value, maximum, i=index: report(i, value, maximum)
                    ) if on_progress is not None else None
        image = _run(engine, settings, seed, steps, instruction, size, images,
                     (width, height), steps_cb, loras=loras)
        if group is None:
            layer = _krita.add_top_layer(doc, names[index], image)
        else:
            inside = group.childNodes()
            layer = nodes.add_paint_layer(doc, group, names[index], image,
                                          above=inside[-1] if inside else None)
        nodes.style(layer, opacity=_opacity(opacities[index]))
        if choice.region:
            nodes.add_transparency_mask(doc, layer, f"Region: {choice.region}", masks[choice.region])
        layers.append(layer)
        per_choice.append({"technique": choice.technique, "weight": choice.weight,
                           "region": choice.region, "opacity": opacities[index],
                           "instruction": instruction,
                           "painting": None if work is None else {
                               "artist": work.artist, "title": work.title, "year": work.year,
                               "source": work.source}})
    if on_progress is not None:
        on_progress(progress.ProgressEvent("layers", len(choices), count))
    doc.refreshProjection()
    recipe = jobs.build_recipe("technique_mix", description, None, settings, seed,
                               _params(width, height, size, steps, techniques=per_choice,
                                       source="canvas", strength=strength, keep_lora=keep),
                               _entries(refs, uploaded), model=wf.KLEIN_UNET)
    path, save_warnings = jobs.save_recipe(recipe, doc.fileName(), settings)
    return MixResult(layers=layers, recipe=recipe, recipe_path=path,
                     warnings=list(warnings) + list(save_warnings))


def swap_faces(doc, reference, selection=None, seed=None, engine=None, settings=None,
               on_progress=None, steps=4):
    """Klein puts the face of the `reference` image on the person of the canvas; with a
    `selection` (drawn, or the faces picked) only that area changes, through the same grown,
    feathered transparency mask as the SDXL face change."""
    from pathlib import Path
    path = Path(reference) if reference else None
    if path is None or not path.is_file():
        raise ValueError("change face needs a reference image with a face")
    if selection is not None:
        masked.check_selection(selection, "change face needs a selection around the faces")
    stages = progress.Stages(on_progress, STAGES)
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    width, height = doc.width(), doc.height()
    size = plan.klein_size(width, height)
    canvas = _visible_canvas(doc)
    _not_blank(canvas)
    stages.start("upload")
    with _krita.scratch() as folder:
        canvas_name = _krita.upload(engine, _krita.scaled(canvas, *size), folder, "face_swap",
                                    "image")
    face = engine.upload(str(path), _krita.unique_name("face_swap", "reference", path))
    instruction = klein_text.face_instruction()
    image = _run(engine, settings, seed, steps, instruction, size, [canvas_name, face],
                 (width, height), stages.start("edit"))
    stages.start("layers")
    layer = _krita.add_top_layer(doc, "Swapped face", image)
    params = _params(width, height, size, steps, reference=str(path), selection=None)
    if selection is not None:
        bbox = (selection.x(), selection.y(), selection.width(), selection.height())
        grow, feather = plan.mask_softening(bbox)
        nodes.add_transparency_mask(doc, layer, "Swapped face area",
                                    _krita.softened_mask(selection, (0, 0, width, height),
                                                         grow, feather))
        params["selection"] = list(bbox)
    recipe = jobs.build_recipe("face_swap", "", None, settings, seed, params,
                               [{"path": str(path), "weight": 1.0, "uploaded": face}],
                               model=wf.KLEIN_UNET)
    return _krita.finish(doc, layer, recipe, [], settings)


OUTLINE_RGB = (0, 255, 0)  # the vision prompt names this colour: "green outline"


def _outlined(crop, mask):
    """The crop with a bright green band drawn just outside the mark (`mask`, same size)."""
    from PyQt5.QtGui import QColor
    width, height = crop.width(), crop.height()
    band = plan.mask_outline(nodes._packed(mask.convertToFormat(QImage.Format_Grayscale8), 1),
                             width, height, thickness=max(2, round(max(width, height) / 170)))
    image = crop.convertToFormat(QImage.Format_ARGB32)
    colour = QColor(*OUTLINE_RGB)
    for index, value in enumerate(band):
        if value:
            image.setPixelColor(index % width, index // width, colour)
    return image


def marked_png(doc, selection, max_side=512):
    """PNG bytes of the marked area with a little context (marks hidden) and a green outline
    around the mark, long side at most `max_side`: what the vision model names for Remove with
    Klein (without the outline it named whatever stood out in the crop)."""
    from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
    masked.check_selection(selection, "remove needs a brush mark or a selection around the area")
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    x, y, w, h = plan.crop_box(bbox, doc.width(), doc.height(), margin_ratio=0.25, min_margin=16)
    crop = _visible_canvas(doc).copy(x, y, w, h)
    mask = _krita.softened_mask(selection, (x, y, w, h), 0, 0)
    if max(w, h) > max_side:
        size = plan.fit_long_side(w, h, max_side)
        crop, mask = _krita.scaled(crop, *size), _krita.scaled(mask, *size)
    crop = _outlined(crop, mask)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    crop.save(buffer, "PNG")
    return bytes(data)
