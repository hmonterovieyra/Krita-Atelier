"""Expand the canvas with Krita's resize and fill the new area into an "Expanded area" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..comfyui import workflows as wf
from ..prompting.enhancer import enhance
from ..workbench import nodes
from ..workbench.compose import add_refine_layer
from . import _krita, jobs, plan, progress

LAYER_NAME = "Expanded area"
MASK_NAME = "Expanded area mask"
CONTEXT_PROMPT = "seamless continuation of the image, same scene, same lighting"
FEATHER = 32


def expand(doc, left=0, top=0, right=0, bottom=0, prompt="", seed=None, engine=None, settings=None,
           on_progress=None, enhanced=None, original_prompt=None):
    """Outpaint the current projection, then grow the canvas with doc.resizeImage (existing
    layers keep their pixels) and add the result masked to the new area, feathered into the
    old edge. The engine runs before the canvas changes, so a failed job leaves it untouched."""
    width, height = doc.width(), doc.height()
    stages = progress.Stages(on_progress, ("upload", "generate", "layers"))
    resize = plan.expand_canvas(width, height, left, top, right, bottom)
    engine, settings = _krita.defaults(engine, settings)
    enhanced = enhanced or enhance(prompt or CONTEXT_PROMPT)
    seed = jobs.resolve_seed(seed)
    src_w, src_h, *pads = plan.scale_expansion(width, height, left, top, right, bottom)
    new_w, new_h = resize[2], resize[3]

    stages.start("upload")
    with _krita.scratch() as folder:
        image = _krita.upload(engine, _krita.scaled(_krita.projection(doc), src_w, src_h),
                              folder, "expand", "image")
    graph = wf.outpaint(settings.sampler(seed), image, enhanced.positive, enhanced.negative, *pads)
    result = _krita.run_image(engine, graph, settings, new_w, new_h, progress=stages.start("generate"))

    stages.start("layers")

    doc.resizeImage(*resize)
    doc.waitForDone()
    mask = nodes.gray_image(plan.expand_mask(width, height, left, top, right, bottom, FEATHER),
                             new_w, new_h)
    layer = add_refine_layer(doc, result, mask, name=LAYER_NAME, mask_name=MASK_NAME)
    recipe = jobs.build_recipe(
        "expand", original_prompt or prompt, enhanced, settings, seed,
        {"left": left, "top": top, "right": right, "bottom": bottom, "old_size": [width, height],
         "new_size": [new_w, new_h], "job_size": [src_w, src_h], "job_padding": pads,
         "feather": FEATHER})
    return _krita.finish(doc, layer, recipe, enhanced.warnings, settings)
