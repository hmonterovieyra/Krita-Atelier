"""Integrate: make a marked object belong to the picture it sits in.

Two layers, so the user can dose each with its opacity:
1. "Integrated colour": the object takes the mean and contrast of each colour channel of a ring
   around it (plan.colour_match_tables), limited to the object; no model involved.
2. "Integrated object": the object plus a margin (room for contact shadows and edges) repainted
   over the colour-matched picture, by SDXL (inpaint at `strength`) or FLUX.2 Klein (an
   instruction), asking for the scene's light, colour grading, grain and well-formed parts.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtGui import QImage

from ..prompting import klein_text
from ..prompting.enhancer import EnhancedPrompt
from ..workbench import nodes
from ..workbench.compose import add_refine_layer
from ..workbench.geometry import check_light_side
from . import _krita, jobs, mark, masked, plan

OPERATION = "integrate"
COLOUR_LAYER = ("Integrated colour", "Integrated colour area")
OBJECT_LAYER = ("Integrated object", "Integrated object area")
DEFAULT_COLOUR = plan.INTEGRATE_COLOUR
DEFAULT_STRENGTH = plan.INTEGRATE_STRENGTH
STATS_SIDE = 128  # colour statistics are read on a copy this small


class EmptyLayer(ValueError):
    ui_key = "error_integrate_layer_empty"


def mark_from_layer(doc, node):
    """Integrate's mark becomes `node`'s object: what its transparency mask shows of it (what
    Add makes), else what is painted on it (a pasted layer); what the mark held is replaced.
    Returns the mark layer."""
    width, height = doc.width(), doc.height()
    alpha = bytes(node.pixelData(0, 0, width, height))[3::4]
    shown = next((child for child in node.childNodes() if child.type() == "transparencymask"),
                 None)
    if shown is not None:
        alpha = bytes(map(min, alpha, bytes(shown.pixelData(0, 0, width, height))))
    if not alpha or max(alpha) < 128:
        raise EmptyLayer(f"layer {node.name()!r} has nothing to integrate")
    mark.clear_mark(doc, OPERATION)
    return mark.mark_from_masks(doc, OPERATION, [nodes.gray_image(alpha, width, height)])


def _rgba(image):
    return nodes._packed(image.convertToFormat(QImage.Format_RGBA8888), 4)


def _colour_tables(region, mask, amount):
    """Lookup tables moving the object (`mask` >= 128) to the ring around it, or None when the
    object has no surroundings in the crop (it fills it)."""
    width, height = plan.fit_long_side(region.width(), region.height(), STATS_SIDE, multiple=1)
    pixels = _rgba(_krita.scaled(region, width, height))
    inside = nodes._packed(_krita.scaled(mask, width, height)
                           .convertToFormat(QImage.Format_Grayscale8), 1)
    ring = plan.mask_outline(inside, width, height,
                             thickness=max(2, int(round(0.08 * max(width, height)))))
    obj = [tuple(pixels[i * 4:i * 4 + 3]) for i, v in enumerate(inside) if v >= 128]
    around = [tuple(pixels[i * 4:i * 4 + 3]) for i, v in enumerate(ring) if v]
    if not obj or not around:
        return None
    return plan.colour_match_tables(obj, around, amount)


def _match_colour(doc, selection, amount):
    """Add the "Integrated colour" layer (step 1); returns (layer or None, params)."""
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    crop = plan.crop_box(bbox, doc.width(), doc.height())
    grow, feather = plan.mask_softening(bbox, "modify")  # the object only, soft edge
    mask = _krita.softened_mask(selection, crop, grow, feather)
    with mark.hidden_marks(doc, None):
        region = _krita.projection(doc).copy(*crop)
    tables = _colour_tables(region, mask, amount)
    if tables is None:
        return None, {"colour_skipped": "no surroundings"}
    data = bytearray(_rgba(region))
    for channel in range(3):
        data[channel::4] = bytes(data[channel::4]).translate(tables[channel])
    width, height = region.width(), region.height()
    matched = QImage(bytes(data), width, height, width * 4, QImage.Format_RGBA8888).copy()
    layer = add_refine_layer(doc, matched.convertToFormat(QImage.Format_ARGB32), mask,
                             x=crop[0], y=crop[1], name=COLOUR_LAYER[0], mask_name=COLOUR_LAYER[1])
    doc.refreshProjection()
    return layer, {}


def _check(selection, light_from, colour, strength):
    masked.check_selection(selection, "integrate needs a brush mark or a selection around the object")
    check_light_side(light_from)
    if not 0 <= colour <= 1:
        raise ValueError(f"colour match amount must be 0..1, got {colour}")
    plan.check_strength(strength)


def integrate(doc, selection, description="", light_from="left", colour=DEFAULT_COLOUR,
              strength=DEFAULT_STRENGTH, seed=None, engine=None, settings=None, on_progress=None,
              klein=False, references=()):
    """Match the marked object's colour to its surroundings (skipped at `colour` 0), then repaint
    it with room for contact shadows: SDXL at `strength`, or FLUX.2 Klein with `klein`. A failed
    repaint leaves no colour layer behind; the integrate mark is discarded on success."""
    _check(selection, light_from, colour, strength)
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    described = " ".join(str(description or "").split())
    colour_layer, colour_params = (_match_colour(doc, selection, colour) if colour > 0
                                   else (None, {}))
    extra = dict(colour_params, colour=colour, light_from=light_from)
    try:
        if klein:
            from . import klein_edit
            return klein_edit.edit_marked(
                doc, selection, OPERATION, described, references=references, seed=seed,
                engine=engine, settings=settings, on_progress=on_progress,
                instruction=klein_text.integrate_instruction(described, light_from),
                extra_params=extra)
        positive, negative = plan.integrate_prompt(described, light_from)
        prompt = EnhancedPrompt(positive=positive, negative=negative, language="en")
        layer, params = masked.inpaint_selection(doc, selection, prompt, seed, strength, engine,
                                                 settings, OPERATION, *OBJECT_LAYER, on_progress)
    except Exception:
        if colour_layer is not None:  # never leave half an integration behind
            colour_layer.remove()
            doc.refreshProjection()
        raise
    recipe = jobs.build_recipe(OPERATION, described, prompt, settings, seed,
                               dict(params, strength=strength, **extra))
    return _krita.finish(doc, layer, recipe, [], settings)
