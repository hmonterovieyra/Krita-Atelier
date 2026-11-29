"""Remove what the mask (brush mark or selection) covers into a new "Removed object" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..prompting.enhancer import enhance
from . import _krita, jobs, masked

LAYER_NAME = "Removed object"
MASK_NAME = "Removed area"
FILL_PROMPT = "clean empty background, seamless continuation of the surroundings"


def remove(doc, selection, prompt="", seed=None, engine=None, settings=None, on_progress=None):
    """Fooocus inpaint (denoise 1.0) on an upscaled crop around the selection; the patch is
    added on top, limited by a transparency mask made from the grown, feathered selection."""
    masked.check_selection(selection, "remove needs a selection around the object")
    engine, settings = _krita.defaults(engine, settings)
    enhanced = enhance(prompt or FILL_PROMPT)
    seed = jobs.resolve_seed(seed)
    layer, params = masked.inpaint_selection(doc, selection, enhanced, seed, 1.0, engine, settings,
                                             "remove", LAYER_NAME, MASK_NAME, on_progress)
    recipe = jobs.build_recipe("remove", prompt, enhanced, settings, seed, params)
    return _krita.finish(doc, layer, recipe, enhanced.warnings, settings)
