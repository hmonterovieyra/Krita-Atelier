"""Shared inpaint pipeline of remove / replace / modify: crop around the mask, upscale the crop,
Fooocus inpaint, scale back, add the patch as a new layer limited by a transparency mask.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..comfyui import workflows as wf
from ..workbench.compose import add_refine_layer
from . import _krita, mark, mask_io, plan, progress

STAGES = ("upload", "generate", "layers")


def check_selection(selection, message):
    if not mask_io.nonempty(selection):
        raise ValueError(message)


def marked_region(doc, selection, operation="remove", context=0.5):
    """(bbox, crop, grow, feather, mask) of a marked area: the selection's box, the crop around it
    with `context` (a share of its long side on each side, plan.crop_box), and the softened mask
    of the crop (plan.mask_softening for `operation`)."""
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    crop = plan.crop_box(bbox, doc.width(), doc.height(), margin_ratio=context)
    grow, feather = plan.mask_softening(bbox, operation)
    return bbox, crop, grow, feather, _krita.softened_mask(selection, crop, grow, feather)


def inpaint_selection(doc, selection, enhanced, seed, denoise, engine, settings, operation,
                      layer_name, mask_name, on_progress=None, mark_operation=...,
                      sharpen=False):
    """Fooocus inpaint at `denoise` on a crop around the selection (a margin of context),
    upscaled to plan.CROP_SIDE (small-region inpaint repaints the surroundings otherwise).
    denoise >= 1.0 fills the mask first, so its content is replaced; lower values keep the
    existing content as a guide. The patch is added on top with a transparency mask from the
    grown, feathered selection; every mark layer is hidden first (no mark may reach the engine)
    and, after success, this operation's mark is discarded while the others are shown again.
    `mark_operation` is the mark this job consumes (default: `operation`); None for a job without
    one, which leaves every mark as it was. With `sharpen` the crop is enlarged by the 4x upscale
    model inside the graph instead of here (for detail work at a low denoise). Returns (layer,
    recipe params)."""
    if mark_operation is ...:
        mark_operation = operation
    stages = progress.Stages(on_progress, STAGES)
    bbox, crop, grow, feather, mask = marked_region(doc, selection, operation)
    cx, cy, cw, ch = crop
    work_w, work_h = plan.fit_long_side(cw, ch, plan.CROP_SIDE)

    with mark.hidden_marks(doc, mark_operation):
        stages.start("upload")
        with _krita.scratch() as folder:
            region = _krita.projection(doc).copy(*crop)
            image = _krita.upload(engine, region if sharpen else _krita.scaled(region, work_w, work_h),
                                  folder, operation, "image")
            mask_name_up = _krita.upload(engine, _krita.engine_mask(_krita.scaled(mask, work_w, work_h)),
                                         folder, operation, "mask")
        graph = wf.inpaint(settings.sampler(seed), image, mask_name_up, enhanced.positive, enhanced.negative,
                           denoise=denoise, upscale_to=(work_w, work_h) if sharpen else None)
        patch = _krita.run_image(engine, graph, settings, cw, ch, progress=stages.start("generate"))
        stages.start("layers")
        layer = add_refine_layer(doc, patch, mask, x=cx, y=cy, name=layer_name, mask_name=mask_name)
    if mark_operation is not None:
        mark.consume(doc, mark_operation, selection)  # the job succeeded: its area is used up
    params = {"selection": list(bbox), "crop": list(crop), "work_size": [work_w, work_h],
              "grow": grow, "feather": feather, "denoise": denoise, "sharpen": sharpen}
    return layer, params
