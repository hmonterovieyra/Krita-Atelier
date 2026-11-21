"""Modify what the mask (brush mark or selection) covers per a prompt, keeping its shape, into a
new "Modified area" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..prompting.enhancer import enhance
from . import _krita, jobs, masked, plan

LAYER_NAME = "Modified area"
MASK_NAME = "Modified area mask"


def modify(doc, selection, prompt, strength=plan.DEFAULT_MODIFY_STRENGTH, seed=None, engine=None,
           settings=None, on_progress=None, enhanced=None, original_prompt=None):
    """Fooocus inpaint with denoise = strength (plan.MODIFY_STRENGTH_RANGE) and no masked fill,
    so the existing content guides the result: low strength keeps it close, high changes more."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("modify needs a prompt describing the change")
    strength = plan.check_strength(strength)
    masked.check_selection(selection, "modify needs a brush mark or a selection around the area")
    engine, settings = _krita.defaults(engine, settings)
    enhanced = enhanced or enhance(prompt)
    seed = jobs.resolve_seed(seed)
    layer, params = masked.inpaint_selection(doc, selection, enhanced, seed, strength, engine, settings,
                                             "modify", LAYER_NAME, MASK_NAME, on_progress)
    recipe = jobs.build_recipe("modify", original_prompt or prompt, enhanced, settings, seed, dict(params, strength=strength))
    return _krita.finish(doc, layer, recipe, enhanced.warnings, settings)
