"""The FLUX.2 Klein versions of the operations: create, edit the canvas, edit a marked area,
repaint with painters and styles, and change a face.

An alternative chosen per tab next to the SDXL operations, never a replacement: each function
adds new layers like its SDXL counterpart and saves a recipe whose model is Klein. Requires Krita
and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtGui import QImage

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
                 "add": ("Added object", "Added object area")}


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


def _run(engine, settings, seed, steps, text, size, images, out_size, stage):
    graph = wf.klein_edit(wf.Klein(seed=seed, steps=steps), text, size[0], size[1], images)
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
                 stages.start("edit"))
    stages.start("layers")
    layer = _krita.add_top_layer(doc, layer_name_ or "Generated", image)
    recipe = jobs.build_recipe("generate", prompt, None, settings, seed,
                               _params(width, height, size, steps, prompt_sent=text),
                               _entries(refs, uploaded), model=wf.KLEIN_UNET)
    return _krita.finish(doc, layer, recipe, warnings, settings)


def edit(doc, instruction, references=(), seed=None, engine=None, settings=None, on_progress=None,
         steps=4):
    """Klein edits the visible canvas following `instruction` (any language: Klein's text encoder
    reads it). `references`: paths or (path, weight); weights are kept in the recipe only, Klein
    has none. The result, at the document size, goes on a new top layer."""
    text = " ".join(str(instruction).split())
    if not text:
        raise ValueError("editing needs an instruction")
    refs, warnings = _references(references)
    stages = progress.Stages(on_progress, STAGES)
    engine, settings = _krita.defaults(engine, settings)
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
                 (width, height), stages.start("edit"))

    stages.start("layers")
    layer = _krita.add_top_layer(doc, LAYER_NAME, image)
    recipe = jobs.build_recipe(OPERATION, text, None, settings, seed,
                               _params(width, height, size, steps), _entries(refs, uploaded),
                               model=wf.KLEIN_UNET)
    return _krita.finish(doc, layer, recipe, warnings, settings)


def edit_marked(doc, selection, kind, text="", references=(), seed=None, engine=None,
                settings=None, on_progress=None, steps=4):
    """Remove, replace, modify or add (`kind`) inside a mark or selection: the same crop and the
    same grown, feathered mask as the SDXL operations. Klein edits the crop, which is centred on
    the mark, from a plain instruction naming the thing (`text`: what to remove, what to put
    instead, the change, what to add); it ignores a mark drawn on a second image, so the mask is
    what limits the change: only the masked area is kept, on a new layer with a transparency
    mask. The mark is consumed like in SDXL."""
    instruction = klein_text.marked_instruction(kind, text)
    masked.check_selection(selection, f"{kind} needs a brush mark or a selection around the area")
    refs, warnings = _references(references)
    stages = progress.Stages(on_progress, STAGES)
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    bbox, crop, grow, feather, mask = masked.marked_region(doc, selection)
    cx, cy, cw, ch = crop
    size = plan.klein_size(cw, ch)
    layer_name_, mask_name = MARKED_LAYERS[kind]

    with mark.hidden_marks(doc, kind):
        stages.start("upload")
        with _krita.scratch() as folder:
            region = _krita.projection(doc).copy(*crop)
            names = [_krita.upload(engine, _krita.scaled(region, *size), folder, kind, "image")]
        uploaded = _upload_references(engine, refs, kind)
        patch = _run(engine, settings, seed, steps, instruction, size, names + uploaded, (cw, ch),
                     stages.start("edit"))
        stages.start("layers")
        layer = add_refine_layer(doc, patch, mask, x=cx, y=cy, name=layer_name_,
                                 mask_name=mask_name)
    mark.discard_mark(doc, kind)
    recipe = jobs.build_recipe(
        kind, text, None, settings, seed,
        _params(doc.width(), doc.height(), size, steps, instruction=instruction,
                selection=list(bbox), crop=list(crop), grow=grow, feather=feather),
        _entries(refs, uploaded), model=wf.KLEIN_UNET)
    return _krita.finish(doc, layer, recipe, warnings, settings)


GROUP_NAME = "Klein techniques"


def mix(doc, choices, description="", masks=None, references=(), seed=None, engine=None,
        settings=None, on_progress=None, lang="en", steps=4, strength=1.0):
    """Repaint the visible canvas once per technique (its catalog phrase as a Klein instruction),
    one "Technique: …" layer each, mixed at their weights and limited to their region like the
    SDXL mix; returns a MixResult. Klein's distilled model cannot repaint part way (a partial
    denoise gives back the photo), so `strength` (0 < s <= 1) is how much of the repaint shows
    over the canvas: below 1 the layers go in a "Klein techniques" group at that opacity, which
    the user can still change in Krita."""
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
    if strength < 1:
        existing = doc.rootNode().childNodes()
        group = nodes.add_group(doc, doc.rootNode(), GROUP_NAME,
                                above=existing[-1] if existing else None)
        nodes.style(group, opacity=_opacity(strength))
    for index, choice in enumerate(choices):
        report(index)
        instruction = klein_text.style_instruction(style_prompt(choice.technique), description)
        steps_cb = (lambda value, maximum, i=index: report(i, value, maximum)
                    ) if on_progress is not None else None
        image = _run(engine, settings, seed, steps, instruction, size, [canvas_name] + uploaded,
                     (width, height), steps_cb)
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
                           "instruction": instruction})
    if on_progress is not None:
        on_progress(progress.ProgressEvent("layers", len(choices), count))
    doc.refreshProjection()
    recipe = jobs.build_recipe("technique_mix", description, None, settings, seed,
                               _params(width, height, size, steps, techniques=per_choice,
                                       source="canvas", strength=strength),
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


def marked_png(doc, selection, max_side=512):
    """PNG bytes of the marked area with a little context (marks hidden), long side at most
    `max_side`: what the vision model names for Remove with Klein."""
    from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
    masked.check_selection(selection, "remove needs a brush mark or a selection around the area")
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    x, y, w, h = plan.crop_box(bbox, doc.width(), doc.height(), margin_ratio=0.25, min_margin=16)
    crop = _visible_canvas(doc).copy(x, y, w, h)
    if max(w, h) > max_side:
        crop = _krita.scaled(crop, *plan.fit_long_side(w, h, max_side))
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    crop.save(buffer, "PNG")
    return bytes(data)
