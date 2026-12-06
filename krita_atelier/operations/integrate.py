"""Integrate: make a marked object belong to the picture it sits in.

A pasted object that still sits on its own rectangle of background is cut out first: BiRefNet's
matte becomes a "Cut-out" transparency mask on the pasted layer (editable, nothing is erased)
and the mark keeps only the object. Then two layers, so the user can dose each with its opacity:
1. "Integrated colour": the object takes the mean and contrast of each colour channel of a ring
   around it (plan.colour_match_tables), limited to the object; no model involved.
2. "Integrated object": the object plus a margin (room for contact shadows and edges) repainted
   over the colour-matched picture, by SDXL (inpaint at `strength`) or FLUX.2 Klein (an
   instruction), asking for the scene's light, colour grading, grain and well-formed parts.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from krita import Selection
from PyQt5.QtCore import QByteArray
from PyQt5.QtGui import QColor, QImage, QPainter

from ..comfyui import workflows as wf
from ..prompting import klein_text
from ..prompting.enhancer import EnhancedPrompt
from ..workbench import nodes
from ..workbench import shadow as shadows
from ..workbench.compose import add_refine_layer
from ..workbench.geometry import check_light_side
from . import _krita, jobs, mark, mask_io, masked, plan

OPERATION = "integrate"
COLOUR_LAYER = ("Integrated colour", "Integrated colour area")
OBJECT_LAYER = ("Integrated object", "Integrated object area")
DEFAULT_COLOUR = plan.INTEGRATE_COLOUR
DEFAULT_STRENGTH = plan.INTEGRATE_STRENGTH
STATS_SIDE = 128  # colour statistics are read on a copy this small
CUTOUT_MASK = "Cut-out"
SHADOW_LAYER = "Contact shadow"
SHADOW_COLOUR = (18, 18, 26)  # a cool near-black, like a shadow under daylight
SHADOW_STRENGTH = 0.6  # the darkest the shadow gets (its layer's opacity doses it further)
SHADOW_SIDE = 512  # the shadow is drawn at this long side at most, then blurred and grown back
SHADOW_BLUR = 25  # blurred by the object's height / this


class EmptyLayer(ValueError):
    ui_key = "error_integrate_layer_empty"


def mark_from_layer(doc, node):
    """Integrate's mark becomes `node`'s object: what its transparency mask shows of it (what
    Add makes), else what is painted on it (a pasted layer); what the mark held is replaced.
    Returns the mark layer."""
    width, height = doc.width(), doc.height()
    alpha = mask_io.alpha(node, (0, 0, width, height))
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


def _match_colour(doc, selection, amount, engine=None, settings=None):
    """Add the "Integrated colour" layer (step 1); returns (layer or None, params). With
    Krita Atelier's PCT-Net node in ComfyUI the object is harmonized by it (a learned colour and
    light transform; on real photos its error was about half the colour match's, which left
    halos), mixed in by `amount`; without it, or when it fails, the object takes the mean and
    spread of the ring around it (plan.colour_match_tables)."""
    bbox = (selection.x(), selection.y(), selection.width(), selection.height())
    crop = plan.crop_box(bbox, doc.width(), doc.height())
    grow, feather = plan.mask_softening(bbox, "modify")  # the object only, soft edge
    mask = _krita.softened_mask(selection, crop, grow, feather)
    with mark.hidden_marks(doc, None):
        region = _krita.projection(doc).copy(*crop)
    params, matched = {"colour_method": "match"}, None
    has_node = getattr(engine, "has_node", None)
    if has_node is not None and has_node(wf.HARMONIZE_NODE):
        try:
            matched = _harmonized(region, mask, amount, engine, settings)
            params["colour_method"] = "pct-net"
        except Exception as exc:  # noqa: BLE001 - the colour match does it; the recipe says why
            params["colour_fallback"] = str(exc)
    if matched is None:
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
    return layer, params


def _harmonized(region, mask, amount, engine, settings):
    """The crop harmonized by PCT-Net, mixed with the crop by `amount` (0..1)."""
    engine, settings = _krita.defaults(engine, settings)
    with _krita.scratch() as folder:
        image = _krita.upload(engine, region, folder, OPERATION, "harmonize")
        mask_name = _krita.upload(engine, _krita.engine_mask(mask), folder, OPERATION, "mask")
    result = _krita.run_image(engine, wf.harmonize(image, mask_name), settings,
                              region.width(), region.height())
    out = region.convertToFormat(QImage.Format_ARGB32)
    painter = QPainter(out)
    painter.setOpacity(amount)
    painter.drawImage(0, 0, result.convertToFormat(QImage.Format_ARGB32))
    painter.end()
    return out


def _pasted(doc, box):
    """The top visible paint layer over the mark's `box` that is an opaque rectangle (a pasted
    object on its own background), with that rectangle; (None, None) when the first layer
    showing there is already a shape or is the photo itself."""
    width, height = doc.width(), doc.height()
    x, y, w, h = box
    for node in reversed(doc.rootNode().childNodes()):
        if not node.visible() or node.type() != "paintlayer":
            continue
        if any(child.type() == "transparencymask" for child in node.childNodes()):
            return None, None  # already limited to a shape
        alpha = mask_io.alpha(node, (0, 0, width, height))
        if not any(alpha[(y + row) * width + x:(y + row) * width + x + w].count(0) != w
                   for row in range(h)):
            continue  # nothing of it under the mark
        rect = plan.opaque_box(alpha, width, height)
        return (node, rect) if rect is not None else (None, None)
    return None, None


def _cut_out(doc, selection, engine, settings):
    """Cut a pasted rectangle's own background away before integrating: BiRefNet's matte of the
    pasted layer goes on it as the "Cut-out" transparency mask, and the returned selection is
    the mark limited to the object. (None, selection) when there is nothing to cut, BiRefNet is
    not installed or it finds no object in the rectangle."""
    has_node = getattr(engine, "has_node", None)
    if has_node is None or not has_node(wf.BIREFNET_NODE):
        return None, selection
    box = (selection.x(), selection.y(), selection.width(), selection.height())
    node, rect = _pasted(doc, box)
    if node is None:
        return None, selection
    x, y, w, h = rect
    pixels = QImage(bytes(node.pixelData(x, y, w, h)), w, h, w * 4, QImage.Format_ARGB32).copy()
    with _krita.scratch() as folder:
        image = _krita.upload(engine, pixels, folder, OPERATION, "pasted")
    graph, save = wf.birefnet(image)
    result = engine.run_nodes(graph, timeout=settings.timeout)
    if result.error is not None:
        raise RuntimeError(f"ComfyUI job failed: {result.error[1]}")
    matte = QImage.fromData(engine.download(result.outputs[save][0]), "PNG")
    matte = nodes.gray_bytes(_krita.scaled(matte, w, h).convertToFormat(QImage.Format_Grayscale8))
    if not plan.matte_usable(matte):
        return None, selection
    width, height = doc.width(), doc.height()
    full = bytearray(width * height)
    for row in range(h):
        full[(y + row) * width + x:(y + row) * width + x + w] = matte[row * w:(row + 1) * w]
    nodes.add_transparency_mask(doc, node, CUTOUT_MASK, nodes.gray_image(full, width, height))
    doc.refreshProjection()
    cut = Selection()
    cut.setPixelData(QByteArray(plan.cut_mark(bytes(selection.pixelData(0, 0, width, height)),
                                              bytes(full))), 0, 0, width, height)
    return node, cut


def _check(selection, light_from, colour, strength, klein=False):
    masked.check_selection(selection, "integrate needs a brush mark or a selection around the object")
    check_light_side(light_from)
    if not 0 <= colour <= 1:
        raise ValueError(f"colour match amount must be 0..1, got {colour}")
    if klein:  # how much Klein changes (klein_edit.edit_marked), up to the whole repaint
        if not 0 < strength <= 1:
            raise ValueError(f"strength must be 0 < s <= 1, got {strength}")
    else:
        plan.check_strength(strength)


def integrate(doc, selection, description="", light_from="left", colour=DEFAULT_COLOUR,
              strength=DEFAULT_STRENGTH, seed=None, engine=None, settings=None, on_progress=None,
              klein=False, references=(), contact_shadow=False):
    """Match the marked object's colour to its surroundings (skipped at `colour` 0), then repaint
    it with room for contact shadows: SDXL at `strength`, or FLUX.2 Klein with `klein` (then
    `strength`, 0 < s <= 1, is how much Klein changes, as in klein_edit.edit_marked); with
    `contact_shadow` a "Contact shadow" layer on top casts it on the ground away from the light
    (workbench.shadow). A failed repaint leaves no colour layer behind; the integrate mark is
    discarded on success."""
    _check(selection, light_from, colour, strength, klein)
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    described = " ".join(str(description or "").split())
    marked = selection
    pasted, selection = _cut_out(doc, selection, engine, settings)
    colour_layer = None
    try:
        colour_layer, colour_params = (_match_colour(doc, selection, colour, engine, settings)
                                       if colour > 0 else (None, {}))
        extra = dict(colour_params, colour=colour, light_from=light_from,
                     **({"contact_shadow": True} if contact_shadow else {}),
                     **({"cut_out": pasted.name()} if pasted is not None else {}))
        area = _object_area(selection) if contact_shadow else None
        if klein:
            from . import klein_edit
            result = klein_edit.edit_marked(
                doc, selection, OPERATION, described, references=references, seed=seed,
                engine=engine, settings=settings, on_progress=on_progress,
                instruction=klein_text.integrate_instruction(described, light_from),
                extra_params=extra, strength=strength)
        else:
            positive, negative = plan.integrate_prompt(described, light_from)
            prompt = EnhancedPrompt(positive=positive, negative=negative, language="en")
            layer, params = masked.inpaint_selection(doc, selection, prompt, seed, strength,
                                                     engine, settings, OPERATION, *OBJECT_LAYER,
                                                     on_progress)
            recipe = jobs.build_recipe(OPERATION, described, prompt, settings, seed,
                                       dict(params, strength=strength, **extra))
            result = _krita.finish(doc, layer, recipe, [], settings)
    except Exception:
        # never leave half an integration behind: no colour layer, the pasted layer uncut
        if colour_layer is not None:
            colour_layer.remove()
        if pasted is not None:
            for child in pasted.childNodes():
                if child.name() == CUTOUT_MASK:
                    child.remove()
        doc.refreshProjection()
        raise
    if pasted is not None:  # the job used the cut mark: the user's selection is used up too
        mark.consume(doc, OPERATION, marked)
    return _with_shadow(doc, result, area, light_from, engine)


def _object_area(selection):
    """(x, y, w, h, the object's mask in that box): read before the job consumes the mark."""
    x, y, w, h = selection.x(), selection.y(), selection.width(), selection.height()
    return x, y, w, h, bytes(selection.pixelData(x, y, w, h))


def _with_shadow(doc, result, area, light_from, engine):
    """The contact shadow after the integration: the mark is already used up, so a failure here
    keeps the integration and says so in a warning instead of failing the whole job."""
    if area is not None:
        try:
            _shadow_layer(doc, area, light_from, engine)
        except Exception as exc:  # noqa: BLE001 - reported as a warning
            result.warnings.append(f"the contact shadow could not be made: {exc}")
    return result


def _shadow_layer(doc, area, light_from, engine):
    """The "Contact shadow" layer on top: the object's shadow on the ground away from the light
    and a contact under its base, blurred and kept off the object itself."""
    x, y, w, h, mask = area
    reach = round(shadows.LENGTH * h) + 4
    below = round(shadows.BACK * h) + 4
    left, top = max(0, x - reach), max(0, y - 4)
    right, bottom = min(doc.width(), x + w + reach), min(doc.height(), y + h + below)
    rw, rh = right - left, bottom - top
    if rw <= 0 or rh <= 0:
        return None
    image = _krita.off_gui(engine, _shadow_image, mask, (x - left, y - top, w, h), rw, rh,
                           light_from)
    layer = _krita.add_top_layer(doc, SHADOW_LAYER, image, left, top)
    doc.refreshProjection()
    return layer


def _shadow_image(mask, box, width, height, light_from):
    """ARGB32 image of the shadow over a `width` x `height` region holding the object's `mask`
    at `box`. Pure work (QImage and bytes): it runs off the GUI thread."""
    bx, by, bw, bh = box
    region = bytearray(width * height)
    for row in range(bh):
        region[(by + row) * width + bx:(by + row) * width + bx + bw] = mask[row * bw:(row + 1) * bw]
    region = bytes(region)
    sw, sh = plan.fit_long_side(width, height, min(SHADOW_SIDE, max(width, height)), multiple=1)
    small = nodes.gray_bytes(_krita.scaled(nodes.gray_image(region, width, height), sw, sh)
                             .convertToFormat(QImage.Format_Grayscale8))
    cast = nodes.gray_image(shadows.cast(small, sw, sh, light_from), sw, sh)
    soft = nodes.blurred(cast, max(2, round(bh * sh / height / SHADOW_BLUR)))
    alpha = nodes.gray_bytes(_krita.scaled(soft, width, height)
                             .convertToFormat(QImage.Format_Grayscale8))
    alpha = bytes(round(a * (255 - m) / 255 * SHADOW_STRENGTH) for a, m in zip(alpha, region))
    image = QImage(width, height, QImage.Format_ARGB32)
    image.fill(QColor(*SHADOW_COLOUR))
    image.setAlphaChannel(nodes.gray_image(alpha, width, height))
    return image
