"""Technique mixing: one generated layer per technique, mixed with Krita layer opacity.

The user picks several techniques with weights (e.g. 70 % oil impasto + 30 % watercolour) and,
optionally, a region mask per technique (background in watercolour, subject in oil). Each
technique is rendered from the same prompt with valid SDXL prompt weights, added as its own named
layer with an opacity that reproduces the requested proportions (`plan.layer_opacities`) and, when
given, a transparency mask that limits it to its region. User layers are never touched.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from dataclasses import dataclass, field, replace

from PyQt5.QtGui import QImage

from .. import catalog, thumbnails
from ..comfyui import workflows as wf
from ..prompting.enhancer import enhance
from ..vision import segment
from ..workbench import nodes
from . import _krita, jobs, mark, models, plan, progress

LAYER_PREFIX = "Technique: "
MIX_OPERATION = "technique_mix"
SOURCES = ("prompt", "canvas")


class EmptyCanvasError(ValueError):
    """There is nothing on the canvas for a technique to repaint."""
    ui_key = "error_empty_canvas"


@dataclass(frozen=True)
class Choice:
    technique: str  # catalog id: style, artist or "artist:facet"
    weight: float = 1.0
    region: str = ""  # key into `masks`; empty means the whole image


@dataclass
class MixResult:
    layers: list
    recipe: object
    recipe_path: object = None
    warnings: list = field(default_factory=list)


def layer_name(technique, lang="en"):
    return LAYER_PREFIX + catalog.load().get(technique).display_name(lang)


def style_prompt(technique, description=""):
    """The repaint prompt of a technique: the painter or style first, with its own technique
    (the catalog phrase), then what the canvas shows. Leading with the style is what makes the
    model paint instead of keeping the photo."""
    entry = catalog.load().get(technique)
    name = entry.display_name("en")
    # "in the style of", never "painting by": SDXL paints a painter's self-portrait over the
    # people in the photo when asked for a painting *by* them
    is_style = isinstance(entry, catalog.Style)
    head = f"{name} painting" if is_style else f"painting in the style of {name}"
    parts = [head, entry.phrase, description]
    return ", ".join(part for part in parts if part)


def style_negative(technique, negative):
    """The repaint negative prompt: a painter lends the technique, never their own face (their
    self-portraits and likeness are pushed away); a style has no face to avoid."""
    entry = catalog.load().get(technique)
    if isinstance(entry, catalog.Style):
        return negative
    painter = entry.artist_name if isinstance(entry, catalog.Facet) else entry.name
    likeness = f"self-portrait, portrait of {painter}, face of {painter}, {painter}"
    return f"{negative}, {likeness}" if negative else likeness


def _people(engine, canvas_name, settings):
    """Upload one mask of every person SAM finds in the uploaded canvas; (name, count, mask), or
    (None, 0, None) when there is nobody."""
    graph = wf.sam3_detect(canvas_name, text="person", prefix="atelier_mix_people")
    pngs = segment.masks_or_none(engine, graph, settings.timeout)
    masks = [image for image in (QImage.fromData(png, "PNG") for png in pngs)
             if not image.isNull() and not plan.canvas_is_blank(_gray_bytes(image))]
    if not masks:
        return None, 0, None
    from PyQt5.QtGui import QPainter
    union = masks[0].convertToFormat(QImage.Format_RGB32)  # white where any person is
    painter = QPainter(union)
    painter.setCompositionMode(QPainter.CompositionMode_Lighten)
    for image in masks[1:]:
        painter.drawImage(0, 0, image.convertToFormat(QImage.Format_RGB32))
    painter.end()
    with _krita.scratch() as folder:
        return _krita.upload(engine, union, folder, "mix", "people"), len(masks), union


def _with_people(image, people_image, union):
    """`image` with the people of `people_image` over it, through a soft-edged people mask."""
    from PyQt5.QtGui import QPainter
    width, height = image.width(), image.height()
    # down and up again: a soft edge that reaches a little past the person (hair, outline)
    soft = _krita.scaled(_krita.scaled(union, max(1, width // 16), max(1, height // 16)),
                         width, height).convertToFormat(QImage.Format_Grayscale8)
    people = people_image.convertToFormat(QImage.Format_ARGB32)
    people.setAlphaChannel(soft)
    result = image.convertToFormat(QImage.Format_ARGB32)
    painter = QPainter(result)
    painter.drawImage(0, 0, people)
    painter.end()
    return result


def _faces(engine, canvas_name, canvas, weight, settings):
    """A face-IP-Adapter reference per face SAM finds in the uploaded canvas (the largest
    plan.MAX_FACE_REFERENCES): a crop of the face, acting only inside a soft ellipse around it."""
    from PyQt5.QtCore import QPointF, QRect, QRectF, Qt
    from PyQt5.QtGui import QBrush, QColor, QPainter, QRadialGradient
    graph = wf.sam3_detect(canvas_name, text="face", prefix="atelier_mix_faces")
    boxes = [segment.mask_bbox(image.convertToFormat(QImage.Format_Grayscale8))
             for image in (QImage.fromData(png, "PNG")
                           for png in segment.masks_or_none(engine, graph, settings.timeout))
             if not image.isNull()]
    boxes = sorted((box for box in boxes if box), key=lambda b: b[2] * b[3], reverse=True)
    references = []
    with _krita.scratch() as folder:
        for x, y, w, h in boxes[:plan.MAX_FACE_REFERENCES]:
            side = max(w, h)
            pad = side // 4  # some hair and jaw: the adapter reads a whole face
            crop = canvas.copy(QRect(x - pad, y - pad, w + 2 * pad, h + 2 * pad).intersected(
                canvas.rect()))
            area = QImage(canvas.width(), canvas.height(), QImage.Format_RGB32)
            area.fill(QColor(0, 0, 0))
            painter = QPainter(area)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.translate(x + w / 2, y + h / 2)
            painter.scale(w / 2 + 0.3 * side, h / 2 + 0.3 * side)
            gradient = QRadialGradient(QPointF(0, 0), 1.0)
            gradient.setColorAt(0.7, QColor(255, 255, 255))  # soft edge: no seam around the face
            gradient.setColorAt(1.0, QColor(0, 0, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawEllipse(QRectF(-1, -1, 2, 2))
            painter.end()
            references.append(wf.Reference(
                _krita.upload(engine, crop, folder, "mix", "face"), weight, face=True,
                mask=_krita.upload(engine, area, folder, "mix", "face_area")))
    return references


def _gray_bytes(image):
    small = _krita.scaled(image, 64, 64).convertToFormat(QImage.Format_RGBA8888)
    return nodes._packed(small, 4)


def clear_mix(doc):
    """Remove the technique layers created by `mix` (only those); False when there were none."""
    removed = False
    for node in doc.rootNode().childNodes():
        if node.type() == "paintlayer" and node.name().startswith(LAYER_PREFIX):
            node.remove()
            removed = True
    if removed:
        doc.refreshProjection()
    return removed


def _opacity(share):
    return int(share * 255 + 0.5)


def _visible_canvas(doc):
    """The projection with every brush mark hidden (marks are inputs, never part of the image)."""
    shown = [node for node in mark.marks(doc) if node.visible()]
    for node in shown:
        node.setVisible(False)
    if shown:
        doc.refreshProjection()
    try:
        return _krita.projection(doc)
    finally:
        for node in shown:
            node.setVisible(True)
        if shown:
            doc.refreshProjection()


def canvas_png(doc, max_side=768):
    """PNG bytes of what the canvas shows (marks hidden), long side at most `max_side`: the
    picture the vision model describes when the user leaves the description empty."""
    from PyQt5.QtCore import QBuffer, QByteArray, QIODevice
    image = _visible_canvas(doc)
    width, height = plan.fit_long_side(doc.width(), doc.height(), max_side) \
        if max(doc.width(), doc.height()) > max_side else (doc.width(), doc.height())
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    _krita.scaled(image, width, height).save(buffer, "PNG")
    return bytes(data)


def mix(doc, prompt, choices, masks=None, seed=None, engine=None, settings=None, references=(),
        on_progress=None, lang="en", analysis=None, interview=None, source="prompt",
        strength=plan.DEFAULT_TECHNIQUE_STRENGTH, fidelity=None, style_reference=None,
        cache_dir=None, people_strength=None, face_identity=None, people_checkpoint=None,
        mood=""):
    """Render each technique and stack the layers mixed at their weights; returns a MixResult.

    `source="prompt"` generates every technique from the prompt. `source="canvas"` repaints what
    the canvas shows (image-to-image at `strength`; the prompt is optional and only describes it);
    `fidelity` (0..1, needs the SDXL union ControlNet) keeps the canvas edges, so a high strength
    changes the painting technique without redrawing the image. `style_reference` (0..1, off by
    default) adds each technique's example (`thumbnails`, cached in `cache_dir`) through IP-Adapter
    strong style transfer: flatter and more graphic, useful for pop art, but it makes painters alike.
    `people_strength` (0..0.95, off by default) repaints the people SAM finds in the canvas lighter
    than the rest: a strong repaint redraws faces as other people, a light one keeps them.
    `face_identity` (0..1, off by default) guides the repaint with a crop of each real face SAM
    finds, through the face IP-Adapter acting only around that face: the people keep their faces
    while everything, bodies included, takes the full technique.
    `people_checkpoint` (a painting model, see `models.people_checkpoint`) repaints the canvas a
    second time with that model and keeps its people over the first repaint: the people are
    painted (faces too) while the rest keeps the painter's look. With nobody found, one repaint.
    `masks` maps region names to document-sized grayscale images (from `vision.segment`)."""
    if source not in SOURCES:
        raise ValueError(f"unknown technique source {source!r}; expected one of {SOURCES}")
    text = " ".join((prompt or "").split())
    from_canvas = source == "canvas"
    if from_canvas:
        strength = plan.check_technique_strength(strength)
        fidelity = plan.check_fidelity(fidelity)
        style_reference = plan.check_style_reference(style_reference)
        people_strength = plan.check_people_strength(people_strength)
        face_identity = plan.check_face_identity(face_identity)
    face_identity = face_identity if from_canvas else None
    people_checkpoint = people_checkpoint if from_canvas else None
    light = plan.people_pass(strength, people_strength) if from_canvas else None
    if not text and not from_canvas:
        raise ValueError("technique mixing needs a prompt")
    choices = list(choices)
    if not choices:
        raise ValueError("technique mixing needs at least one technique")
    names = [layer_name(choice.technique, lang) for choice in choices]  # unknown id: KeyError now
    opacities = plan.layer_opacities([choice.weight for choice in choices])
    masks = masks or {}
    for choice in choices:
        if choice.region and choice.region not in masks:
            raise KeyError(f"no mask for region {choice.region!r}")
        if choice.region:
            mask = masks[choice.region]
            if mask.width() != doc.width() or mask.height() != doc.height():
                raise ValueError(f"region mask must be {doc.width()}x{doc.height()}, "
                                 f"got {mask.width()}x{mask.height()}")
    width, height = doc.width(), doc.height()
    gen_w, gen_h = plan.generation_size(width, height)
    canvas = None
    if from_canvas:
        canvas = _visible_canvas(doc)
        probe = _krita.scaled(canvas, 64, 64).convertToFormat(QImage.Format_RGBA8888)
        if plan.canvas_is_blank(nodes._packed(probe, 4)):
            raise EmptyCanvasError("the canvas is empty: generate or open an image before "
                                   "applying a technique to it")
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    specs = jobs.normalize_reference_specs(references)
    find_people = bool(light or people_checkpoint)
    first = 1 if find_people or face_identity else 0  # people and faces are found first
    count = len(choices) + 1 + first

    def report(stage, index, value=None, maximum=None):
        if on_progress is not None:
            on_progress(progress.ProgressEvent(stage, index, count, value, maximum))

    with _krita.scratch() as folder:
        refs = _krita.reference_inputs(engine, specs, folder, "mix", gen_w, gen_h)
    if from_canvas:
        with _krita.scratch() as folder:
            canvas_image = _krita.scaled(canvas, gen_w, gen_h)
            canvas_name = _krita.upload(engine, canvas_image, folder, "mix", "canvas")
    people_mask, people_found, people_union, faces = None, 0, None, []
    if first:
        report("segment", 0)
    if find_people:
        people_mask, people_found, people_union = _people(engine, canvas_name, settings)
    if not people_found:
        people_checkpoint = None  # nobody to paint with the people model: one repaint
    if face_identity:
        faces = _faces(engine, canvas_name, canvas_image, face_identity, settings)
    layers, per_choice = [], []
    for index, choice in enumerate(choices):
        report("generate", first + index)
        enhanced = enhance(text or names[index], "painting", [(choice.technique, 1.0)])
        guides = list(refs.adapters) + faces
        style_name = None
        # the same seed keeps the composition aligned between techniques, so blending does not ghost
        if from_canvas:
            if style_reference:
                example = thumbnails.thumbnail(text or "a portrait", choice.technique, engine,
                                               settings=settings, cache_dir=cache_dir)
                style_name = engine.upload(str(example), _krita.unique_name("mix", "style", example))
                guides.append(wf.Reference(style_name, style_reference, style=True))
            enhanced = type(enhanced)(positive=style_prompt(choice.technique, text),
                                      negative=style_negative(choice.technique, enhanced.negative),
                                      language=enhanced.language,
                                      warnings=list(enhanced.warnings), source=enhanced.source)
            enhanced = jobs.with_phrases(enhanced, refs.phrases + [mood])
            graph = wf.image_to_image(settings.sampler(seed), canvas_name, enhanced.positive,
                                      enhanced.negative, strength, references=guides,
                                      prefix="atelier_mix",
                                      structure=wf.Structure(strength=fidelity) if fidelity else None,
                                      protect=wf.Protect(people_mask, light)
                                      if people_mask and light and not people_checkpoint else None,
                                      guides=refs.guides)
            if people_checkpoint:
                people_sampler = replace(settings.sampler(seed), checkpoint=people_checkpoint,
                                         **models.sampler_profile(people_checkpoint))
                people_graph = wf.image_to_image(
                    people_sampler, canvas_name, enhanced.positive, enhanced.negative, strength,
                    references=guides, prefix="atelier_mix",
                    structure=wf.Structure(strength=fidelity) if fidelity else None,
                    guides=refs.guides)
        else:
            enhanced = jobs.with_phrases(enhanced, refs.phrases + [mood])
            graph = wf.text_to_image(settings.sampler(seed), enhanced.positive, enhanced.negative,
                                     gen_w, gen_h, prefix="atelier_mix", references=guides,
                                     guides=refs.guides)
        steps = (lambda value, maximum, i=first + index: report("generate", i, value, maximum)
                 ) if on_progress is not None else None
        image = _krita.run_image(engine, graph, settings, width, height, progress=steps)
        if from_canvas and people_checkpoint:
            people_image = _krita.run_image(engine, people_graph, settings, width, height,
                                            progress=steps)
            image = _with_people(image, people_image, people_union)
        layer = _krita.add_top_layer(doc, names[index], image)
        nodes.style(layer, opacity=_opacity(opacities[index]))
        if choice.region:
            nodes.add_transparency_mask(doc, layer, f"Region: {choice.region}", masks[choice.region])
        layers.append(layer)
        per_choice.append({"technique": choice.technique, "weight": choice.weight,
                           "region": choice.region, "opacity": opacities[index],
                           "positive": enhanced.positive, "negative": enhanced.negative,
                           "seed": seed, "style_reference": style_name})
    report("layers", first + len(choices))
    doc.refreshProjection()
    base = enhance(text or ", ".join(names), "painting", [])
    recipe = jobs.build_recipe(
        MIX_OPERATION, text, base, settings, seed,
        {"techniques": per_choice, "width": width, "height": height,
         "generation_width": gen_w, "generation_height": gen_h, "source": source,
         "strength": strength if from_canvas else None,
         "fidelity": fidelity if from_canvas else None,
         "style_reference": style_reference if from_canvas else None,
         "people_strength": light, "people_found": people_found if find_people else None,
         "people_checkpoint": people_checkpoint,
         "face_identity": face_identity, "faces_found": len(faces) if face_identity else None},
        refs.entries, analysis=analysis, interview=interview)
    path, warnings = jobs.save_recipe(recipe, doc.fileName(), settings)
    return MixResult(layers=layers, recipe=recipe, recipe_path=path, warnings=list(warnings))
