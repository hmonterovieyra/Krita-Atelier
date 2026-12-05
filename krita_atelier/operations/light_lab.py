"""Light Lab: change the lighting of a photo or a drawing, with two engines.

- Light layers (no AI, instant, fully editable): an "Atelier light" group over the untouched
  picture with "Shadows" (Multiply, where less than average of the key light arrives, opened by
  the ambient fill) and one coloured layer per light (key and fill in Color dodge, so light multiplies what is
  there and darks stay dark, as real light does; rim in Screen, a glow on dark edges) whose
  transparency mask is the light's field (workbench.light.light_field: its direction, elevation,
  hardness and, when given, the picture's depth, near things catching more light). Every layer
  can be dimmed, recoloured, moved or turned off afterwards.
- AI relight (FLUX.2 Klein or IC-Light): the picture repainted with the light in words; an
  "Atelier relight" group keeps the relit picture only as light ("Relit light") and brings the
  photo's own detail back ("Original detail", in Grain merge), so skin, texture, edges, faces and
  identity stay. With the plugin's light transfer node in ComfyUI both are split along the photo's
  edges (a guided filter: no halo, nothing of the model's own detail); without it Krita's
  Gaussian blur and high pass split them.

Both can be limited to a region: the subject, the background (the subject's mask inverted) or a
selection, as the group's transparency mask. Requires Krita and PyQt5.
"""
from dataclasses import replace

from PyQt5.QtGui import QImage

from ..comfyui import workflows as wf
from ..workbench import light as lt
from ..workbench import nodes
from . import _krita, jobs, mark, plan, progress
from .klein_edit import _params, _run

LAYERS = "light_layers"
RELIGHT = "relight"
ICLIGHT = "relight_iclight"
GROUP = "Atelier light"
RELIT_GROUP = "Atelier relight"
BLENDS = {"key": "dodge", "fill": "dodge", "rim": "screen"}
RIM_GAIN = 0.7  # a rim's glow colour is scaled by this
DODGE_GAIN = 0.45  # a dodge light's colour is scaled by this: at most about 1.8 times brighter
LIGHT_NAMES = {"key": "Key light", "fill": "Fill light", "rim": "Rim light"}
SHADOW_COLOUR = (40, 40, 60)
STEPS = 4
STAGES = ("upload", "edit", "layers")
INVERT = bytes(range(255, -1, -1))  # a bytes.translate table: white becomes black


def _mask_bytes(mask, width, height):
    data = bytes(mask) if isinstance(mask, (bytes, bytearray)) else bytes(nodes.gray_bytes(mask))
    if len(data) != width * height:
        raise ValueError(f"the region mask must be {width} x {height}")
    return data


def region_mask(region, mask, width, height):
    """The group's mask for `region` (document-sized gray bytes), or None for the whole picture."""
    if region not in lt.REGIONS:
        raise ValueError(f"region must be one of {lt.REGIONS}, got {region!r}")
    if region == "whole":
        return None
    if mask is None:
        raise ValueError(f"the {region} region needs its mask")
    data = _mask_bytes(mask, width, height)
    return data.translate(bytes(255 - v for v in range(256))) if region == "background" else data


def _scaled_gray(data, w, h, width, height, soften=False):
    image = nodes.gray_image(data, w, h)
    if soften:  # a rim from a small grid: blurred before it grows, no staircase edge
        image = nodes.blurred(image, 3).convertToFormat(QImage.Format_Grayscale8)
    return nodes.gray_bytes(_krita.scaled(image, width, height))


def _small(data, width, height, w, h):
    return bytes(_scaled_gray(data, width, height, w, h))


def _layer(doc, parent, name, rgb, blend, alpha=None, opacity=255, above=None):
    width, height = doc.width(), doc.height()
    layer = nodes.add_paint_layer(doc, parent, name, nodes.solid(width, height, rgb), above=above)
    nodes.style(layer, blend=blend, opacity=opacity)
    if alpha is not None:
        nodes.add_transparency_mask(doc, layer, name + " field", nodes.gray_image(alpha, width,
                                                                                    height))
    return layer


def _top(doc):
    existing = nodes.top_level(doc)
    return existing[-1] if existing else None


def light_layers(doc, setup, region="whole", mask=None, depth=None, settings=None):
    """The light layers of `setup` (workbench.light.Setup) in a group on top. `depth`: gray bytes
    at workbench.light.field_size of the document (near is bright), e.g. from `depth_field`."""
    width, height = doc.width(), doc.height()
    area = region_mask(region, mask, width, height)
    w, h = lt.field_size(width, height)
    if depth is not None and len(depth) != w * h:
        raise ValueError(f"depth must have w * h = {w * h} values, got {len(depth)}")
    subject = _small(area, width, height, w, h) if area is not None and region != "background" else None
    if subject is None and mask is not None:
        subject = _small(_mask_bytes(mask, width, height), width, height, w, h)
    _, settings = _krita.defaults(None, settings)
    group = nodes.add_group(doc, doc.rootNode(), GROUP, above=_top(doc))
    group.setVisible(False)  # one refresh when it is complete
    try:
        key = setup.key()
        key_field = lt.light_field(key, w, h, depth, subject)
        _layer(doc, group, "Shadows", SHADOW_COLOUR, "multiply",
               alpha=_scaled_gray(lt.shadow_field(key_field, setup.shadow, setup.ambient), w, h,
                                  width, height))
        for light in setup.lights:
            small = key_field if light is key else lt.light_field(light, w, h, depth, subject)
            if BLENDS[light.role] == "dodge":  # only where more than average arrives
                small = lt.split_field(small)[0]
            scale = bytes(round(v * light.intensity) for v in range(256))
            rgb = light.rgb()
            rgb = tuple(round(c * (DODGE_GAIN if BLENDS[light.role] == "dodge" else RIM_GAIN))
                        for c in rgb)
            _layer(doc, group, LIGHT_NAMES[light.role], rgb, BLENDS[light.role],
                   alpha=_scaled_gray(small.translate(scale), w, h, width, height,
                                      soften=light.direction == "back"),
                   above=group.childNodes()[-1])
        if area is not None:
            nodes.add_transparency_mask(doc, group, "Light area",
                                        nodes.gray_image(area, width, height))
    except Exception:
        group.remove()
        raise
    group.setVisible(True)
    recipe = jobs.build_recipe(LAYERS, setup.mood, None, settings, 0,
                               {"setup": lt.to_dict(setup), "region": region,
                                "depth": depth is not None, "width": width, "height": height},
                               model="")
    recipe = replace(recipe, checkpoint="")  # no model ran
    return _krita.finish(doc, group, recipe, [], settings)


def detail_radius(width, height):
    """The radius (px) the relit picture is blurred at: Klein's picture is about one megapixel
    scaled up, so detail finer than its scale comes from the photo."""
    return max(2, round(max(width, height) / 250))


def _transfer(engine, settings, picture, relit, radius):
    """(light, detail) document-sized QImages from the plugin's light transfer node, or None when
    ComfyUI lacks it (then Krita's blur and high pass split them)."""
    has_node = getattr(engine, "has_node", None)
    if has_node is None or not has_node(wf.LIGHT_TRANSFER_NODE):
        return None
    with _krita.scratch() as folder:
        photo = _krita.upload(engine, picture, folder, RELIGHT, "photo")
        light = _krita.upload(engine, relit, folder, RELIGHT, "relit")
    graph, saves = wf.light_transfer(photo, light, radius)
    result = engine.run_nodes(graph, timeout=settings.timeout)
    if result.error is not None:
        raise RuntimeError(f"ComfyUI job failed: {result.error[1]}")
    width, height = picture.width(), picture.height()
    return tuple(_krita.scaled(QImage.fromData(engine.download(result.outputs[saves[key]][0]),
                                               "PNG").convertToFormat(QImage.Format_ARGB32),
                               width, height) for key in ("light", "detail"))


def _relit_group(doc, picture, relit, radius, area, detail=None, split=None, name=RELIT_GROUP,
                 above=None):
    """The "Atelier relight" group: the light, the photo's detail over it in Grain merge (limited
    to `detail`, gray bytes, when given: there `relit` itself shows as "New background") and
    `area` as the group's mask. `split` is the light transfer node's (light, detail); without it
    `relit` (a document-sized QImage) is blurred as the light and the photo's high pass is the
    detail. `name` and `above` (the node it goes just over; default the top) place the group."""
    width, height = doc.width(), doc.height()
    group = nodes.add_group(doc, doc.rootNode(), name, above=above or _top(doc))
    group.setVisible(False)
    try:
        if split is not None:
            low = nodes.add_paint_layer(doc, group, "Relit light", split[0])
        else:
            low = nodes.add_paint_layer(doc, group, "Relit light", relit)
            nodes.apply_filter(doc, low, "gaussian blur", {"horizRadius": radius,
                                                           "vertRadius": radius,
                                                           "lockAspect": True})
        under = low
        if detail is not None:  # the new background as painted: blurring it only softens it
            under = nodes.add_paint_layer(doc, group, "New background",
                                          relit.convertToFormat(QImage.Format_ARGB32), above=low)
            nodes.add_transparency_mask(doc, under, "Background", nodes.gray_image(
                bytes(detail).translate(INVERT), width, height))
        if split is not None:
            high = nodes.add_paint_layer(doc, group, "Original detail", split[1], above=under)
        else:
            high = nodes.add_paint_layer(doc, group, "Original detail",
                                         picture.convertToFormat(QImage.Format_ARGB32),
                                         above=under)
            nodes.apply_filter(doc, high, "gaussianhighpass", {"blurAmount": radius})
        nodes.style(high, blend="grain_merge")
        if detail is not None:
            nodes.add_transparency_mask(doc, high, "Subject detail",
                                        nodes.gray_image(detail, width, height))
        if area is not None:
            nodes.add_transparency_mask(doc, group, "Relight area",
                                        nodes.gray_image(area, width, height))
    except Exception:
        group.remove()
        raise
    group.setVisible(True)
    return group


def _split(engine, settings, picture, relit, given, width, height, size):
    """The light transfer node's (light, detail) or None, and the radius used: the one `given`,
    else one that suits the node (workbench.light.transfer_radius) or Krita's blur."""
    radius = lt.transfer_radius(width, size[0]) if given is None else max(1, int(given))
    split = _transfer(engine, settings, picture, relit, radius)
    if split is None and given is None:
        radius = detail_radius(width, height)
    return split, radius


def relight(doc, setup, words="", region="whole", mask=None, seed=None, engine=None,
            settings=None, on_progress=None, radius=None):
    """FLUX.2 Klein relights the picture as `setup` and `words` describe; only its low frequencies
    are kept, the photo's detail is brought back (see the module doc)."""
    width, height = doc.width(), doc.height()
    area = region_mask(region, mask, width, height)
    instruction = lt.relight_instruction(lt.relight_phrase(setup, words))
    given = radius
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    stages = progress.Stages(on_progress, STAGES)
    size = plan.klein_size(width, height)
    with mark.hidden_marks(doc, None):
        picture = _krita.projection(doc)
    stages.start("upload")
    with _krita.scratch() as folder:
        name = _krita.upload(engine, _krita.scaled(picture, *size), folder, RELIGHT, "image")
    relit = _run(engine, settings, seed, STEPS, instruction, size, [name], (width, height),
                 stages.start("edit"))
    stages.start("layers")
    split, radius = _split(engine, settings, picture, relit, given, width, height, size)
    group = _relit_group(doc, picture, relit, radius, area, split=split)
    params = _params(width, height, size, STEPS, instruction=instruction, setup=lt.to_dict(setup),
                     region=region, detail_radius=radius,
                     detail_transfer="gaussian" if split is None else "guided")
    recipe = jobs.build_recipe(RELIGHT, words, None, settings, seed, params, model=wf.KLEIN_UNET)
    return _krita.finish(doc, group, recipe, [], settings)


class IcLightMissing(RuntimeError):
    """ComfyUI lacks IC-Light's node or files, or BiRefNet's node."""
    ui_key = "error_iclight_missing"


def iclight_relight(doc, setup, words="", region="whole", mask=None, keep_background=False,
                    seed=None, engine=None, settings=None, on_progress=None, radius=None):
    """IC-Light (SD 1.5) relights the subject BiRefNet finds as `setup` and `words` describe, in
    the same "Atelier relight" group as `relight`. New light (the default): the key light's
    gradient starts the picture and IC-Light paints a background to match; the photo's detail
    comes back only on the subject. keep_background: the photo's own background conditions the
    light and its detail comes back everywhere."""
    width, height = doc.width(), doc.height()
    area = region_mask(region, mask, width, height)
    given = radius
    engine, settings = _krita.defaults(engine, settings)
    missing = list(engine.iclight_missing())
    has_node = getattr(engine, "has_node", None)
    if has_node is None or not has_node(wf.BIREFNET_NODE):
        missing.append(wf.BIREFNET_NODE)
    if missing:
        raise IcLightMissing("IC-Light needs ComfyUI-IC-Light, its models and BiRefNet; missing: "
                             + ", ".join(missing))
    seed = jobs.resolve_seed(seed)
    stages = progress.Stages(on_progress, STAGES)
    size = lt.iclight_size(width, height)
    key = setup.key()
    prompt = lt.iclight_prompt(setup, words)
    colour = "#%02x%02x%02x" % key.rgb()
    position = lt.iclight_position(key.direction)
    with mark.hidden_marks(doc, None):
        picture = _krita.projection(doc)
    stages.start("upload")
    with _krita.scratch() as folder:
        name = _krita.upload(engine, _krita.scaled(picture, *size), folder, ICLIGHT, "image")
    stages.start("edit")
    graph, saves = wf.iclight_relight(name, prompt, position, colour, *size, seed,
                                      keep_background=keep_background)
    result = engine.run_nodes(graph, timeout=settings.timeout)
    if result.error is not None:
        raise RuntimeError(f"ComfyUI job failed: {result.error[1]}")
    relit = _krita.scaled(QImage.fromData(engine.download(result.outputs[saves["relit"]][0]),
                                          "PNG"), width, height)
    detail = None
    if not keep_background:
        matte = QImage.fromData(engine.download(result.outputs[saves["matte"]][0]), "PNG")
        detail = bytes(nodes.gray_bytes(_krita.scaled(
            matte.convertToFormat(QImage.Format_Grayscale8), width, height)))
    stages.start("layers")
    split, radius = _split(engine, settings, picture, relit, given, width, height, size)
    group = _relit_group(doc, picture, relit, radius, area, detail, split)
    params = {"prompt": prompt, "setup": lt.to_dict(setup), "region": region,
              "keep_background": bool(keep_background), "light_position": position,
              "colour": colour, "size": list(size), "detail_radius": radius,
              "detail_transfer": "gaussian" if split is None else "guided", "steps": 25,
              "cfg": 2.0, "sampler": "dpmpp_2m", "scheduler": "karras",
              "iclight": wf.ICLIGHT_FBC if keep_background else wf.ICLIGHT_FC,
              "width": width, "height": height}
    recipe = jobs.build_recipe(ICLIGHT, words, None, settings, seed, params,
                               model=wf.ICLIGHT_CHECKPOINT)
    return _krita.finish(doc, group, recipe, [], settings)


def depth_field(doc, engine=None, settings=None):
    """DA3-Small's depth of the picture (near is bright) at workbench.light.field_size, or None
    when ComfyUI does not list the depth model."""
    from .finishing import depth_ready
    engine, settings = _krita.defaults(engine, settings)
    if not depth_ready(engine):
        return None
    width, height = doc.width(), doc.height()
    w, h = lt.field_size(width, height)
    with mark.hidden_marks(doc, None):
        picture = _krita.projection(doc)
    with _krita.scratch() as folder:
        image = _krita.upload(engine, picture, folder, LAYERS, "depth")
    graph, saves = wf.depth_map(image)
    result = engine.run_nodes(graph, timeout=settings.timeout)
    if result.error is not None:
        raise RuntimeError(f"ComfyUI job failed: {result.error[1]}")
    depth = QImage.fromData(engine.download(result.outputs[saves["depth"]][0]), "PNG")
    return bytes(nodes.gray_bytes(_krita.scaled(depth, w, h)))
