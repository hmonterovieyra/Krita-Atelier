"""Replace what the mask (brush mark or selection) covers by a new object described by a prompt,
into a new "Replaced object" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..prompting.enhancer import enhance
from . import _krita, jobs, masked

LAYER_NAME = "Replaced object"
MASK_NAME = "Replaced area"


def replace(doc, selection, prompt, seed=None, engine=None, settings=None, on_progress=None,
            enhanced=None, original_prompt=None):
    """Like `remove`, but the masked area is filled (denoise 1.0) with the enhanced prompt of
    the new object instead of background."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("replace needs a prompt describing the new object")
    masked.check_selection(selection, "replace needs a brush mark or a selection around the object")
    engine, settings = _krita.defaults(engine, settings)
    enhanced = enhanced or enhance(prompt)
    seed = jobs.resolve_seed(seed)
    layer, params = masked.inpaint_selection(doc, selection, enhanced, seed, 1.0, engine, settings,
                                             "replace", LAYER_NAME, MASK_NAME, on_progress)
    recipe = jobs.build_recipe("replace", original_prompt or prompt, enhanced, settings, seed, params)
    return _krita.finish(doc, layer, recipe, enhanced.warnings)
