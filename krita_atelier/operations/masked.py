"""Shared inpaint pipeline of remove / replace / modify: crop around the mask, upscale the crop,
Fooocus inpaint, scale back, add the patch as a new layer limited by a transparency mask.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..comfyui import workflows as wf
from ..workbench.compose import add_refine_layer
from . import _krita, mark, plan, progress

STAGES = ("upload", "generate", "layers")


def check_selection(selection, message):
    if selection is None or selection.width() <= 0 or selection.height() <= 0:
        raise ValueError(message)


def inpaint_selection(doc, selection, enhanced, seed, denoise, engine, settings, operation,
                      layer_name, mask_name, on_progress=None):
    """Fooocus inpaint at `denoise` on a crop around the selection (a margin of context),
    upscaled to plan.CROP_SIDE (small-region inpaint repaints the surroundings otherwise).
    denoise >= 1.0 fills the mask first, so its content is replaced; lower values keep the
    existing content as a guide. The patch is added on top with a transparency mask from the
    grown, feathered selection; every mark layer is hidden first (no mark may reach the engine)
    and, after success, this operation's mark is discarded while the others are shown again.
    Returns (layer, recipe params)."""
    stages = progress.Stages(on_progress, STAGES)
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    crop = plan.crop_box(bbox, doc.width(), doc.height())
    cx, cy, cw, ch = crop
    work_w, work_h = plan.fit_long_side(cw, ch, plan.CROP_SIDE)
    grow, feather = plan.mask_softening(bbox)
    mask = _krita.softened_mask(selection, crop, grow, feather)

    with mark.hidden_marks(doc, operation):
        stages.start("upload")
        with _krita.scratch() as folder:
            image = _krita.upload(engine, _krita.scaled(_krita.projection(doc).copy(*crop), work_w, work_h),
                                  folder, operation, "image")
            mask_name_up = _krita.upload(engine, _krita.engine_mask(_krita.scaled(mask, work_w, work_h)),
                                         folder, operation, "mask")
        graph = wf.inpaint(settings.sampler(seed), image, mask_name_up, enhanced.positive, enhanced.negative,
                           denoise=denoise)
        patch = _krita.run_image(engine, graph, settings, cw, ch, progress=stages.start("generate"))
        stages.start("layers")
        layer = add_refine_layer(doc, patch, mask, x=cx, y=cy, name=layer_name, mask_name=mask_name)
    mark.discard_mark(doc, operation)  # the job succeeded: this mark did its job
    params = {"selection": list(bbox), "crop": list(crop), "work_size": [work_w, work_h],
              "grow": grow, "feather": feather, "denoise": denoise}
    return layer, params
