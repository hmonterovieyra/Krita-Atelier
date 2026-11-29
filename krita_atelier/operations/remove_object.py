"""Remove what the Krita selection covers into a new "Removed object" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..comfyui import workflows as wf
from ..prompting.enhancer import enhance
from ..workbench.compose import add_refine_layer
from . import _krita, jobs, plan

LAYER_NAME = "Removed object"
MASK_NAME = "Removed area"
FILL_PROMPT = "clean empty background, seamless continuation of the surroundings"


def remove(doc, selection, prompt="", seed=None, engine=None, settings=None):
    """Fooocus inpaint (denoise 1.0) on an upscaled crop around the selection; the patch is
    added on top, limited by a transparency mask made from the grown, feathered selection."""
    if selection is None or selection.width() <= 0 or selection.height() <= 0:
        raise ValueError("remove needs a selection around the object")
    engine, settings = _krita.defaults(engine, settings)
    enhanced = enhance(prompt or FILL_PROMPT)
    seed = jobs.resolve_seed(seed)
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    crop = plan.crop_box(bbox, doc.width(), doc.height())
    cx, cy, cw, ch = crop
    work_w, work_h = plan.fit_long_side(cw, ch, plan.CROP_SIDE)
    grow, feather = plan.mask_softening(bbox)
    mask = _krita.softened_mask(selection, crop, grow, feather)

    with _krita.scratch() as folder:
        image = _krita.upload(engine, _krita.scaled(_krita.projection(doc).copy(*crop), work_w, work_h),
                              folder, "remove", "image")
        mask_name = _krita.upload(engine, _krita.engine_mask(_krita.scaled(mask, work_w, work_h)),
                                  folder, "remove", "mask")
    graph = wf.inpaint(settings.sampler(seed), image, mask_name, enhanced.positive, enhanced.negative,
                       denoise=1.0)
    patch = _krita.run_image(engine, graph, settings, cw, ch)

    layer = add_refine_layer(doc, patch, mask, x=cx, y=cy, name=LAYER_NAME, mask_name=MASK_NAME)
    recipe = jobs.build_recipe(
        "remove", prompt, enhanced, settings, seed,
        {"selection": list(bbox), "crop": list(crop), "work_size": [work_w, work_h],
         "grow": grow, "feather": feather, "denoise": 1.0})
    return _krita.finish(doc, layer, recipe, enhanced.warnings)
