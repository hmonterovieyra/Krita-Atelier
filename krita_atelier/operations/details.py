"""Enhance details: repaint every face, hand and foot at a higher resolution.

SAM 3.1 finds the chosen kinds in one graph (`vision.detect`); each detection big enough is
repainted with Fooocus inpaint on a crop around it, upscaled to plan.CROP_SIDE, at the chosen
strength and with that body part's own prompt, as its own "Enhanced <kind>" layer with a soft
transparency mask. The original layers and the user's marks are left as they were.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from dataclasses import dataclass, field

from ..prompting.enhancer import EnhancedPrompt
from ..vision import detect
from . import _krita, jobs, masked, plan

OPERATION = "enhance_details"
LAYER_NAMES = {kind: f"Enhanced {kind}" for kind in plan.DETAIL_KINDS}


@dataclass
class DetailsResult:
    layers: list
    recipe: object
    recipe_path: object = None
    warnings: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)  # kind -> parts repainted


def enhance_details(doc, kinds, strength=plan.DEFAULT_DETAIL_STRENGTH, seed=None, engine=None,
                    settings=None, on_progress=None):
    """Repaint each chosen kind ("face", "hand", "foot") found on the canvas."""
    kinds = plan.check_detail_kinds(kinds)
    strength = plan.check_detail_strength(strength)
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    found = detect.detect(doc, [(plan.DETAIL_KINDS[kind].concept, []) for kind in kinds],
                          engine=engine, settings=settings, on_progress=on_progress)
    layers, repainted, counts = [], [], {kind: 0 for kind in kinds}
    for kind in kinds:
        spec = plan.DETAIL_KINDS[kind]
        prompt = EnhancedPrompt(positive=spec.positive, negative=spec.negative, language="en")
        items = [item for item in found.items
                 if item.name == spec.concept and plan.worth_detailing(item.bbox)][:plan.MAX_DETAILS]
        for item in items:
            selection = detect.selection_from_masks([found.masks[item.key]])
            layer, params = masked.inpaint_selection(
                doc, selection, prompt, seed, strength, engine, settings, OPERATION,
                LAYER_NAMES[kind], f"{LAYER_NAMES[kind]} area", mark_operation=None, sharpen=True)
            layers.append(layer)
            counts[kind] += 1
            repainted.append({"kind": kind, "bbox": list(item.bbox), **params})
    recipe = jobs.build_recipe(OPERATION, ", ".join(kinds), None, settings, seed,
                               {"kinds": kinds, "strength": strength, "details": repainted})
    path, warnings = jobs.save_recipe(recipe, doc.fileName())
    return DetailsResult(layers, recipe, path, list(warnings), counts)
