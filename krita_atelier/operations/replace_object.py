"""Replace what the mask (brush mark or selection) covers by a new object described by a prompt.

Filling the mark with the new object's prompt often painted background only (the model keeps
the scene), so the old object is removed like Remove does (a "Replaced object" layer limited by
the "Replaced area" mask) and the new one is added in its place like Add object does: generated
alone on green, keyed, placed with the mark's height and blended with a light repaint.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..prompting.enhancer import enhance
from . import _krita, add_object, jobs, masked, plan, progress
from .remove_object import FILL_PROMPT

LAYER_NAME = "Replaced object"
MASK_NAME = "Replaced area"
LIGHT_FROM = "left"
STAGES = masked.STAGES + add_object.STAGES


def _offset(on_progress, first):
    """Report a step's stages after the previous step's, as one operation."""
    if on_progress is None:
        return None
    return lambda event: on_progress(progress.ProgressEvent(
        event.stage, first + event.index, len(STAGES), event.value, event.maximum))


def replace(doc, selection, prompt, seed=None, engine=None, settings=None, on_progress=None,
            enhanced=None, original_prompt=None):
    """Remove what the selection covers (Fooocus inpaint at denoise 1.0 with a background
    prompt), then add the new object (`enhanced`, else `prompt`) standing on the bottom centre of
    the selection, as tall as it. The mark is discarded only when both steps succeed; a failure
    leaves no layer behind."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("replace needs a prompt describing the new object")
    masked.check_selection(selection, "replace needs a brush mark or a selection around the object")
    engine, settings = _krita.defaults(engine, settings)
    enhanced = enhanced or enhance(prompt)
    seed = jobs.resolve_seed(seed)
    removed, removal = masked.inpaint_selection(
        doc, selection, enhance(FILL_PROMPT), seed, 1.0, engine, settings, "replace", LAYER_NAME,
        MASK_NAME, _offset(on_progress, 0), mark_operation=None)
    feet_x, feet_y, height = plan.placement_from_selection(
        selection.x(), selection.y(), selection.width(), selection.height())
    try:
        added = add_object.add_object(
            doc, enhanced.positive, feet_x, feet_y, height, light_from=LIGHT_FROM, seed=seed,
            engine=engine, settings=settings, on_progress=_offset(on_progress, len(masked.STAGES)),
            enhanced=enhanced, original_prompt=original_prompt or prompt,
            mark_operation="replace", operation="replace", extra_params={"removal": removal})
    except Exception:
        removed.remove()  # never leave half a replacement behind; the mark is still there
        doc.refreshProjection()
        raise
    return jobs.OperationResult(layer=removed, recipe=added.recipe, recipe_path=added.recipe_path,
                                warnings=added.warnings)
