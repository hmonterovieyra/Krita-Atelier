"""Add an object, animal or person with the proven Krita-native pipeline.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtGui import QImage

from ..comfyui import workflows as wf
from ..prompting.enhancer import enhance
from ..workbench import geometry
from ..workbench.compose import add_refine_layer, compose_object
from ..workbench.options import ComposeOptions
from ..vision import segment
from . import _krita, jobs, mark, plan, progress

GROUP_NAME = "Added object"
OBJECT_SIZE = (832, 1216)
REFINE_DENOISE = 0.42
REFINE_MARGIN = 0.35  # crop margin around the object (fraction of its long side), room for shadows
STAGES = ("generate", "cut", "upload", "refine", "layers")


def add_object(doc, prompt, feet_x, feet_y, height, light_from="left", seed=None,
               engine=None, settings=None, options=None, on_progress=None, enhanced=None,
               original_prompt=None, mark_operation="add", operation="add_object",
               extra_params=None):
    """1) generate the object alone on a plain grey background, lit from `light_from`; 2) cut it
    out with SAM 3 (a green key removed green objects too);
    3) compose_object: group with shadows, filter masks and rim light; 4) low-denoise Fooocus
    refine on an upscaled crop around it, added as "AI refine" with a transparency mask.
    With a selection, plan.placement_from_selection gives feet_x, feet_y and height.
    `mark_operation` is the mark this job consumes (Replace adds its object for its own mark);
    `operation` names the recipe, which also keeps `extra_params`."""
    geometry.check_light_side(light_from)
    stages = progress.Stages(on_progress, STAGES)
    engine, settings = _krita.defaults(engine, settings)
    options = options or ComposeOptions(light_from=light_from)
    seed = jobs.resolve_seed(seed)
    # the translated text when there is one: the model and SAM read English
    description = enhanced.positive if enhanced is not None else prompt
    obj_enhanced = enhance(plan.object_prompt(description, light_from))
    obj_w, obj_h = OBJECT_SIZE
    graph = wf.text_to_image(settings.sampler(seed), obj_enhanced.positive, obj_enhanced.negative, obj_w, obj_h)
    generated = _krita.run_image(engine, graph, settings, progress=stages.start("generate")).convertToFormat(
        QImage.Format_RGBA8888)
    stages.start("cut")
    cutout, bbox = _cut_out(engine, settings, generated, plan.object_subject(description))
    root = doc.rootNode()
    existing = root.childNodes()
    group = compose_object(doc, cutout, bbox, height, feet_x, feet_y, name=GROUP_NAME, options=options,
                           above=existing[-1] if existing else None)
    try:
        with mark.hidden_marks(doc, mark_operation):  # no mark ever reaches the engine
            result = _refine(doc, engine, settings, seed, prompt, light_from, cutout, bbox, height,
                             feet_x, feet_y, obj_enhanced, stages, enhanced, original_prompt,
                             operation, extra_params)
    except Exception:
        group.remove()  # never leave a half-built object behind; the mark is shown again
        doc.refreshProjection()
        raise
    mark.discard_mark(doc, mark_operation)  # the job succeeded: the mark did its job
    return result


def _cut_out(engine, settings, generated, subject):
    """The generated object with its background made transparent by SAM 3's mask of `subject`
    (every instance found), and the box of what is kept."""
    from PyQt5.QtGui import QPainter
    with _krita.scratch() as folder:
        name = _krita.upload(engine, generated, folder, "add_object", "object")
    graph = wf.sam3_detect(name, text=subject, prefix="atelier_add_object_cut")
    masks = [image.convertToFormat(QImage.Format_RGB32)
             for image in (QImage.fromData(png, "PNG")
                           for png in segment.masks_or_none(engine, graph, settings.timeout))
             if not image.isNull()]
    if not masks:
        raise ValueError("could not cut out the generated object; try another seed or a simpler "
                         "description")
    union = masks[0]
    painter = QPainter(union)
    painter.setCompositionMode(QPainter.CompositionMode_Lighten)
    for mask in masks[1:]:
        painter.drawImage(0, 0, mask)
    painter.end()
    union = _krita.scaled(union, generated.width(), generated.height()).convertToFormat(
        QImage.Format_Grayscale8)
    bbox = segment.mask_bbox(union)
    if bbox is None:
        raise ValueError("could not cut out the generated object; try another seed or a simpler "
                         "description")
    cutout = generated.convertToFormat(QImage.Format_ARGB32)
    cutout.setAlphaChannel(union)
    return cutout.convertToFormat(QImage.Format_RGBA8888), bbox


def _refine(doc, engine, settings, seed, prompt, light_from, cutout, bbox, height, feet_x, feet_y,
            obj_enhanced, stages, enhanced=None, original_prompt=None, operation="add_object",
            extra_params=None):
    placement = geometry.place_object(bbox, height, feet_x, feet_y)
    crop = plan.crop_box((placement.x, placement.y, placement.width, placement.height),
                         doc.width(), doc.height(), margin_ratio=REFINE_MARGIN)
    cx, cy, cw, ch = crop
    work_w, work_h = plan.fit_long_side(cw, ch, plan.CROP_SIDE)
    obj = _krita.scaled(cutout.copy(*bbox), placement.width, placement.height)
    grow, feather = plan.mask_softening((0, 0, placement.width, placement.height), "add_object")
    mask = _krita.softened_mask(_krita.selection_from_alpha(obj, placement.x, placement.y),
                                crop, grow, feather)

    enhanced = enhanced or enhance(prompt)
    stages.start("upload")
    with _krita.scratch() as folder:
        image = _krita.upload(engine, _krita.scaled(_krita.projection(doc).copy(*crop), work_w, work_h),
                              folder, "add_object", "image")
        mask_name = _krita.upload(engine, _krita.engine_mask(_krita.scaled(mask, work_w, work_h)),
                                  folder, "add_object", "mask")
    graph = wf.inpaint(settings.sampler(seed), image, mask_name, enhanced.positive, enhanced.negative,
                       denoise=REFINE_DENOISE)
    patch = _krita.run_image(engine, graph, settings, cw, ch, progress=stages.start("refine"))
    stages.start("layers")
    layer = add_refine_layer(doc, patch, mask, x=cx, y=cy)

    recipe = jobs.build_recipe(
        operation, original_prompt or prompt, enhanced, settings, seed,
        {"feet_x": feet_x, "feet_y": feet_y, "height": height, "light_from": light_from,
         "object_prompt": obj_enhanced.positive, "object_negative": obj_enhanced.negative,
         "object_size": list(OBJECT_SIZE), "object_bbox": list(bbox), "crop": list(crop),
         "work_size": [work_w, work_h], "refine_denoise": REFINE_DENOISE, **(extra_params or {})})
    return _krita.finish(doc, layer, recipe, enhanced.warnings, settings)
