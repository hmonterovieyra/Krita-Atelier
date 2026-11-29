"""Add an object, animal or person with the proven Krita-native pipeline.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtGui import QImage

from ..comfyui import workflows as wf
from ..imaging.key import key_green
from ..prompting.enhancer import enhance
from ..workbench import geometry, nodes
from ..workbench.compose import add_refine_layer, compose_object
from ..workbench.options import ComposeOptions
from . import _krita, jobs, mark, plan, progress

GROUP_NAME = "Added object"
OBJECT_SIZE = (832, 1216)
REFINE_DENOISE = 0.42
REFINE_MARGIN = 0.35  # crop margin around the object (fraction of its long side), room for shadows
STAGES = ("generate", "upload", "refine", "layers")


def add_object(doc, prompt, feet_x, feet_y, height, light_from="left", seed=None,
               engine=None, settings=None, options=None, on_progress=None, enhanced=None,
               original_prompt=None):
    """1) generate the object alone on flat green, lit from `light_from`; 2) key it out;
    3) compose_object: group with shadows, filter masks and rim light; 4) low-denoise Fooocus
    refine on an upscaled crop around it, added as "AI refine" with a transparency mask.
    With a selection, plan.placement_from_selection gives feet_x, feet_y and height."""
    geometry.check_light_side(light_from)
    stages = progress.Stages(on_progress, STAGES)
    engine, settings = _krita.defaults(engine, settings)
    options = options or ComposeOptions(light_from=light_from)
    seed = jobs.resolve_seed(seed)
    obj_enhanced = enhance(plan.object_prompt(prompt, light_from))
    obj_w, obj_h = OBJECT_SIZE
    graph = wf.text_to_image(settings.sampler(seed), obj_enhanced.positive, obj_enhanced.negative, obj_w, obj_h)
    generated = _krita.run_image(engine, graph, settings, progress=stages.start("generate")).convertToFormat(
        QImage.Format_RGBA8888)

    keyed = key_green(nodes._packed(generated, 4), generated.width(), generated.height())
    if keyed.bbox is None:
        raise ValueError("the green-screen key removed the whole object; try another seed or prompt")
    cutout = QImage(keyed.rgba, generated.width(), generated.height(), generated.width() * 4,
                    QImage.Format_RGBA8888).copy()
    root = doc.rootNode()
    existing = root.childNodes()
    group = compose_object(doc, cutout, keyed.bbox, height, feet_x, feet_y, name=GROUP_NAME, options=options,
                           above=existing[-1] if existing else None)
    try:
        with mark.hidden_marks(doc, "add"):  # the yellow placement mark never reaches the engine
            result = _refine(doc, engine, settings, seed, prompt, light_from, cutout, keyed, height,
                             feet_x, feet_y, obj_enhanced, stages, enhanced, original_prompt)
    except Exception:
        group.remove()  # never leave a half-built object behind; the mark is shown again
        doc.refreshProjection()
        raise
    mark.discard_mark(doc, "add")  # the job succeeded: the placement mark did its job
    return result


def _refine(doc, engine, settings, seed, prompt, light_from, cutout, keyed, height, feet_x, feet_y,
            obj_enhanced, stages, enhanced=None, original_prompt=None):
    placement = geometry.place_object(keyed.bbox, height, feet_x, feet_y)
    crop = plan.crop_box((placement.x, placement.y, placement.width, placement.height),
                         doc.width(), doc.height(), margin_ratio=REFINE_MARGIN)
    cx, cy, cw, ch = crop
    work_w, work_h = plan.fit_long_side(cw, ch, plan.CROP_SIDE)
    obj = _krita.scaled(cutout.copy(*keyed.bbox), placement.width, placement.height)
    grow, feather = plan.mask_softening((0, 0, placement.width, placement.height))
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
        "add_object", original_prompt or prompt, enhanced, settings, seed,
        {"feet_x": feet_x, "feet_y": feet_y, "height": height, "light_from": light_from,
         "object_prompt": obj_enhanced.positive, "object_negative": obj_enhanced.negative,
         "object_size": list(OBJECT_SIZE), "object_bbox": list(keyed.bbox), "crop": list(crop),
         "work_size": [work_w, work_h], "refine_denoise": REFINE_DENOISE})
    return _krita.finish(doc, layer, recipe, enhanced.warnings)
