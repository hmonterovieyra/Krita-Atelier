"""Landscape: find the sky, the vegetation and the water, show them as masks the user retouches,
preview their colour (and a new sky), then apply or discard, like Portrait.

1. `analyze`: SAM 3.1 looks for each area's concepts (workbench.landscape); the sky's mask is
   refined by colour (cables and poles out, the gaps by the poles in).
2. `show_masks` / `read_masks` / `edit_mask`: one coloured layer per area ("Atelier landscape
   masks"), painted or erased by the user and read back.
3. `apply`: the preview, a pass-through group ("Atelier landscape") under the masks, one filter
   layer per control limited to its area, the new sky and, with Match the light, a colour
   balance on everything but the sky. The photo is left as it is.
4. `replace_sky`: FLUX.2 Klein paints the photo with another sky; only the sky's mask is kept.
5. `commit` bakes the preview into one "Retouched landscape" layer; `discard` removes it all.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from dataclasses import dataclass, field, replace

from krita import Selection
from PyQt5.QtCore import QByteArray
from PyQt5.QtGui import QColor, QImage, QPainter

from .. import export_names
from ..vision import detect, segment
from ..workbench import face_parts as fp
from ..workbench import landscape as ls
from ..workbench import nodes
from . import _krita, mark, mask_io, mask_layers, plan, preview

GROUP = "Atelier landscape"
MASKS = "Atelier landscape masks"
RETOUCHED = "Retouched landscape"  # export_names.GENERATED_LAYERS
MASK_LAYER = "Mask: {area}"
NEW_SKY = "New sky"
NEW_WATER = "New water"
NEW_LAYERS = {"sky": NEW_SKY, "water": NEW_WATER}
SKY_LIGHT = "Sky light"
MASK_OPACITY = 128
LIMIT = 12  # instances of each concept, with "forest" among them (workbench.landscape)
FRINGE = 60  # the sky's edge band, where the old sky is traded pixel by pixel: long side / this
FRINGE_KNOWN = 64  # a colour mean over less than this coverage (of 255) is not trusted: from a
# few pixels the premultiplied blur gave wrong colours, and white blots by the cables
CLEAN_CHANGE = 24  # a pixel this different (grey levels) from the analyzed photo was cleaned
CLEAN_NEAR = 20  # what a clean up removed joins the sky within the long side / this of it
CLEAN_MEANS = 40  # the sky's colour near a pixel: its mean over the long side / this
THIN = 400  # a dark line in the sky thinner than about the long side / this is a cable (11 px
# on a 4310 px photo): it joins the sky; a pole, a lamp or a roof edge is thicker and stays out
THICK_CORE = 200  # once blurred, a thick part keeps at least this
THICK_EDGE = 96  # the margin kept around a thick part: where its blur is this strong (a cable
# reaching a pole or a roof is covered closer to it than with any trace of the blur)
CABLE_MARGIN = 600  # Klein's cables are filled this wide around where they were: long side / this
SKY_BAND = 80  # the sky's band of possible gaps: the long side / this (15 px on 1216)
EDGE = 600  # areas' soft edge: the long side / this (2 px on 1216: cables stay crisp)
NAMES = {"sky": "Sky", "vegetation": "Vegetation", "water": "Water"}


@dataclass
class Scene:
    rect: tuple  # the whole document
    masks: dict  # area -> Grayscale8 QImage of the document's size
    original: QImage = None
    version: int = 0
    extra: dict = field(default_factory=dict)
    pieces: dict = field(default_factory=dict)  # area -> [mask_layers.Piece], as found


def layer_name(area, control):
    return f"{NAMES[area]} {control}"


def _union(images, width, height):
    out = QImage(width, height, QImage.Format_RGB32)
    out.fill(0)
    painter = QPainter(out)
    painter.setCompositionMode(QPainter.CompositionMode_Lighten)
    for image in images:
        painter.drawImage(0, 0, image.convertToFormat(QImage.Format_RGB32))
    painter.end()
    return out.convertToFormat(QImage.Format_Grayscale8)


def find_group(doc):
    return next((node for node in nodes.top_level(doc) if node.name() == GROUP), None)


# What a clean up, Smooth artifacts or Remove leaves takes something out of the photo: under the
# preview, so a new sky covers where it was. Made after the new sky it landed on top and showed
# the old sky along every removed cable (reported on a real photo).
REMOVALS = ("Cleaned", "Smoothed", "Removed object")


def _removals_under(doc):
    """Move the removal layers above the preview (REMOVALS, tagged or not) right under it,
    in their order; False when there was nothing to move."""
    group = find_group(doc)
    if group is None:
        return False
    top = nodes.top_level(doc)
    at = next(i for i, node in enumerate(top) if node.uniqueId() == group.uniqueId())
    moving = [node for node in top[at + 1:]
              if export_names.untag(node.name())[0] in REMOVALS]
    below = top[at - 1] if at else None
    for node in moving:
        node.remove()
        doc.rootNode().addChildNode(node, below)
        below = node
    return bool(moving)


def _masks_group(doc):
    return next((node for node in nodes.top_level(doc) if node.name() == MASKS), None)


def _plain_canvas(doc):
    """The canvas without the landscape preview, its masks and the Detect preview."""
    hidden = [node for node in (find_group(doc), _masks_group(doc))
              if node is not None and node.visible()]
    for node in hidden:
        node.setVisible(False)
    try:
        with preview.hidden(doc):
            return detect._canvas(doc)
    finally:
        for node in hidden:
            node.setVisible(True)
        if hidden:
            doc.refreshProjection()


def analyze(doc, areas=ls.AREAS, engine=None, settings=None):
    """The areas found (only `areas`, e.g. those the local model sees), as document masks."""
    engine, settings = _krita.defaults(engine, settings)
    w, h = doc.width(), doc.height()
    canvas = _plain_canvas(doc)
    concepts = [concept for area in areas for concept in ls.CONCEPTS[area]]
    masks, pieces = {}, {}
    if concepts:
        with _krita.scratch() as folder:
            image, _size = segment.upload_canvas(engine, canvas, folder, "landscape")
        found = detect.segment_concepts(engine, image, concepts, (w, h), settings.timeout,
                                        limit=LIMIT)  # one mask a concept was slower (154 s)
        for area in areas:
            objects = [(concept, obj) for concept in ls.CONCEPTS[area]
                       for obj in found.get(concept, [])]
            if objects:
                masks[area] = [obj.mask for _c, obj in objects]
                pieces[area] = [(concept, obj) for concept, obj in objects]
    # pixel by pixel (4.6 s on a 4310 px photo): on the job's worker thread
    return _krita.off_gui(engine, _scene, canvas, masks, pieces, w, h)


def _scene(canvas, found, pieces, w, h):
    """The Scene from SAM's masks: each area's union, the sky refined, the pieces cut to it.
    Pure work (QImage and bytes, no Krita call)."""
    masks = {area: _union(images, w, h) for area, images in found.items()}
    extra = {}
    if "sky" in masks:
        masks["sky"], extra["sky_gaps"] = _sky_and_gaps(canvas, masks["sky"])
    rect = (0, 0, w, h)
    for area, objects in pieces.items():  # each detection on its own, within the area's mask
        kept = []
        for concept, obj in objects:
            mask = obj.mask
            if area == "sky":  # the cables the sky's mask leaves out stay out of its pieces
                mask = nodes.gray_image(bytes(map(min, nodes.gray_bytes(mask.convertToFormat(
                    QImage.Format_Grayscale8)), nodes.gray_bytes(masks["sky"]))), w, h)
            piece = mask_layers.piece_of(concept, mask, obj.bbox, rect)
            if piece is not None:
                kept.append(piece)
        pieces[area] = kept
    return Scene(rect, masks, canvas.copy(0, 0, w, h), extra=extra, pieces=pieces)


def canvas_signature(doc):
    """The top-level layers besides the landscape's own (cheap): it changes when a clean up (or
    any job) adds a layer after the analysis."""
    own = {GROUP, MASKS}
    return tuple(node.uniqueId().toString() for node in nodes.top_level(doc)
                 if node.name() not in own)


def follow_canvas(doc, scene):
    """The scene with its sky's mask following the photo as it is now: what a clean up removed
    after the analysis (a lamp, a pole, a cable over the sky) was left out of the sky's mask and
    showed through a new sky as a ghost of the old one; now it joins the sky when it has the
    sky's colour (landscape.join_cleaned). The mask layer follows. The same scene when nothing
    over the sky changed."""
    if "sky" not in scene.masks or scene.original is None:
        return scene
    x, y, w, h = scene.rect
    canvas = _plain_canvas(doc).copy(x, y, w, h)
    changed = nodes.difference(scene.original, canvas).translate(
        bytes(0 if v < CLEAN_CHANGE else 255 for v in range(256)))
    if not any(changed):
        return scene
    sky = scene.masks["sky"].convertToFormat(QImage.Format_Grayscale8)
    long_side = max(w, h)
    near = nodes.gray_bytes(nodes.blurred(sky, max(2, long_side // CLEAN_NEAR))).translate(
        bytes([0] + [255] * 255))
    local = nodes.bgra_bytes(nodes.masked_mean(canvas, sky, max(2, long_side // CLEAN_MEANS)))
    joined = ls.join_cleaned(nodes.bgra_bytes(canvas.convertToFormat(QImage.Format_ARGB32)),
                             local, nodes.gray_bytes(sky), changed, near)
    if joined == nodes.gray_bytes(sky):
        return replace(scene, original=canvas.copy())
    mask = nodes.gray_image(joined, w, h)
    group = _masks_group(doc)
    if group is not None:  # the user reads the masks back from their layers
        layer = next((c for c in group.childNodes()
                      if c.name() == MASK_LAYER.format(area="sky")), None)
        if layer is not None:
            mask_layers.write(layer, scene.rect, joined, ls.MASK_COLOURS["sky"])
            doc.refreshProjection()
    return replace(scene, masks=dict(scene.masks, sky=mask), original=canvas.copy(),
                   version=scene.version + 1)


def _refined_sky(canvas, mask):
    """SAM's sky without the poles and lamps in it, with the sky-coloured gaps around it; thin
    gaps in it (cables, what a clean up left of them: SAM leaves them out too) join it, so a new
    sky has no line through it."""
    return _sky_and_gaps(canvas, mask)[0]


def _sky_and_gaps(canvas, mask):
    """(the refined sky, the thin gaps it took in: where the cables were) as Grayscale8."""
    w, h = mask.width(), mask.height()
    reach = max(2, round(max(w, h) / SKY_BAND))
    band = nodes.gray_bytes(nodes.blurred(mask, reach)).translate(bytes([0] + [255] * 255))
    sam = nodes.gray_bytes(mask.convertToFormat(QImage.Format_Grayscale8))
    sky = ls.refine_sky(nodes.bgra_bytes(canvas), sam, band)
    filled = _thin_gaps_filled(sky, w, h)
    gaps = bytes(255 if f >= 128 and s < 128 else 0 for f, s in zip(filled, sky))
    return nodes.gray_image(filled, w, h), nodes.gray_image(gaps, w, h)


def _thin_gaps_filled(sky, w, h):
    """`sky` with every gap thinner than about the long side / THIN next to it filled; what is
    thicker (a pole, a lamp, a roof, the ground) stays out. Qt's shrink-and-grow blur: only a
    thick part keeps its full strength once blurred."""
    reach = max(3, round(max(w, h) / THIN))
    grown = lambda data: nodes.gray_bytes(nodes.blurred(nodes.gray_image(data, w, h), reach))  # noqa: E731
    rest = sky.translate(bytes([255] * 128 + [0] * 128))  # what is not sky
    core = grown(rest).translate(bytes(0 if v < THICK_CORE else 255 for v in range(256)))
    thick = grown(core).translate(bytes(0 if v < THICK_EDGE else 255 for v in range(256)))
    near = grown(sky).translate(bytes([0] + [255] * 255))
    return ls.cover_thin(sky, near, thick)


# -- the masks as layers ----------------------------------------------------------------------

def _mask_image(scene, area):
    w, h = scene.rect[2], scene.rect[3]
    image = QImage(w, h, QImage.Format_ARGB32)
    image.fill(QColor(*ls.MASK_COLOURS[area]))
    mask = scene.masks.get(area)
    if mask is None:
        mask = QImage(w, h, QImage.Format_Grayscale8)
        mask.fill(0)
    image.setAlphaChannel(mask)
    return image.convertToFormat(QImage.Format_ARGB32)


def show_masks(doc, scene):
    """One coloured layer per area (every area: one not found can be painted), shown."""
    group = _masks_group(doc)
    if group is None:
        group = nodes.add_group(doc, doc.rootNode(), MASKS)
        x, y, w, h = scene.rect
        for area in reversed(ls.AREAS):
            layer = nodes.new_paint_layer(doc, MASK_LAYER.format(area=area))
            group.addChildNode(layer, None)
            layer.setPixelData(QByteArray(nodes.bgra_bytes(_mask_image(scene, area))), x, y, w, h)
            layer.setOpacity(MASK_OPACITY)
    group.setVisible(True)  # never moved: Krita empties a group taken out and put back
    doc.refreshProjection()
    return group


def set_masks_visible(doc, visible):
    group = _masks_group(doc)
    if group is not None:
        group.setVisible(visible)
        doc.refreshProjection()
    return group is not None


def read_masks(doc, scene):
    """The areas as the user left the mask layers; an empty layer is no area."""
    group = _masks_group(doc)
    if group is None:
        return scene
    x, y, w, h = scene.rect
    layers = {child.name(): child for child in group.childNodes()}
    masks = {}
    for area in ls.AREAS:
        layer = layers.get(MASK_LAYER.format(area=area))
        if layer is None:
            continue
        alpha = mask_io.alpha(layer, (x, y, w, h))
        if any(alpha):
            masks[area] = nodes.gray_image(alpha, w, h)
    return replace(scene, masks=masks, version=scene.version + 1)


def mask_layer(doc, scene, area):
    """The area's mask layer, the masks shown."""
    group = show_masks(doc, scene)
    return next(child for child in group.childNodes()
                if child.name() == MASK_LAYER.format(area=area))


def edit_mask(app, doc, scene, area, mode="add"):
    """Show the masks, make this area's mask layer the active one and take the brush in its
    colour; `mode` as mark.activate_colour (add, erase, soften)."""
    layer = mask_layer(doc, scene, area)
    doc.setActiveNode(layer)
    return mark.activate_colour(app, doc, ls.MASK_COLOURS[area], mode)


# -- the preview ------------------------------------------------------------------------------

def _soft(scene, mask, inside=False):
    """The mask with a soft edge; `inside` keeps the softness within the mask (the sky: its
    soft edge spread over thin cables and half covered them with the new sky)."""
    scale = max(2, round(max(scene.rect[2], scene.rect[3]) / EDGE))
    soft = nodes.gray_bytes(nodes.blurred(mask, scale))
    if inside:
        soft = bytes(map(min, soft, nodes.gray_bytes(mask)))
    return soft


def _selection(scene, soft):
    x, y, w, h = scene.rect
    sel = Selection()
    sel.setPixelData(QByteArray(soft), x, y, w, h)
    return sel


def _expected(scene):
    names = {layer_name(area, control) for area in scene.masks for control in ls.controls(area)}
    if "sky" in scene.masks:
        names |= {NEW_SKY, SKY_LIGHT}
    if "water" in scene.masks:
        names.add(NEW_WATER)
    return names


_BUILT = {}  # document -> the masks' version the preview was built for


def _build(doc, scene):
    masks = _masks_group(doc)
    above = None
    if masks is not None:  # the preview goes right under the masks
        siblings = nodes.top_level(doc)
        index = next(i for i, node in enumerate(siblings) if node.name() == MASKS)
        above = siblings[index - 1] if index else None
    group = nodes.add_group(doc, doc.rootNode(), GROUP, above=above)
    group.setPassThroughMode(True)
    group.setVisible(False)  # built hidden: Krita recomputes the image once, when it is shown
    for area, name in NEW_LAYERS.items():  # first: the area's own sliders then act on them
        if area in scene.masks:
            new = nodes.new_paint_layer(doc, name)
            group.addChildNode(new, None)
            new.setVisible(False)
    for area in ls.AREAS:
        if area not in scene.masks:
            continue
        soft = _soft(scene, scene.masks[area], inside=area == "sky")
        for layer in ls.layers(area, {}):
            node = doc.createFilterLayer(layer_name(area, layer.control),
                                         nodes.configured_filter(layer.filter, layer.properties),
                                         _selection(scene, soft))
            group.addChildNode(node, None)
    if "sky" in scene.masks:  # the light of the new sky on everything else
        rest = bytes(255 - v for v in _soft(scene, scene.masks["sky"], inside=True))
        light = doc.createFilterLayer(SKY_LIGHT, nodes.configured_filter("colorbalance", {}),
                                      _selection(scene, rest))
        group.addChildNode(light, None)
        light.setVisible(False)
    _BUILT[id(doc)] = scene.version
    group.setVisible(True)
    return group


def apply(doc, scene, values, sky=None, sky_strength=100, sky_warmth=0, water=None,
          water_strength=100):
    """Show `values` ({area: {control: value}}), the new `sky` and `water` (images from
    `area_image` or `photo_image`) at their strength and, with a `sky_warmth`, the new sky's light
    on the rest, as the preview. Returns the names of the layers that change something."""
    _removals_under(doc)
    group = find_group(doc)
    children = {child.name(): child for child in group.childNodes()} if group else {}
    if set(children) != _expected(scene) or _BUILT.get(id(doc), scene.version) != scene.version:
        if group is not None:
            group.remove()
        group = _build(doc, scene)
        children = {child.name(): child for child in group.childNodes()}
    group.setVisible(True)
    shown = []
    x, y, w, h = scene.rect
    for area, image, strength in (("sky", sky, sky_strength), ("water", water, water_strength)):
        if area not in scene.masks:
            continue
        new = children[NEW_LAYERS[area]]
        new.setVisible(False)
        if image is not None and strength:
            new.setPixelData(QByteArray(nodes.bgra_bytes(image)), x, y, w, h)
            new.setOpacity(round(255 * strength / 100))
            new.setVisible(True)
            shown.append(new.name())
    if "sky" in scene.masks:
        light = children[SKY_LIGHT]
        light.setVisible(False)
        if sky is not None and sky_strength and sky_warmth:
            shift = round(sky_warmth * sky_strength / 100)
            light.setFilter(nodes.configured_filter("colorbalance", {
                "cyan_red_midtones": shift, "magenta_blue_midtones": -shift,
                "cyan_red_highlights": shift, "preserve_luminosity": True}))
            light.setVisible(True)
            shown.append(SKY_LIGHT)
    for area in ls.AREAS:
        if area not in scene.masks:
            continue
        for layer in ls.layers(area, values.get(area, {})):
            node = children[layer_name(area, layer.control)]
            node.setFilter(nodes.configured_filter(layer.filter, layer.properties))
            node.setVisible(layer.shown)
            if layer.shown:
                shown.append(node.name())
    # Krita does not redraw a filter layer whose filter changed: without this refresh the
    # sliders showed nothing on screen (reported). It takes up to 3.6 s on a 4225 px photo, below
    # the desktop's "not responding" (the preview is built hidden, so it is the only long step)
    _krita.breathe()
    doc.refreshProjection()
    return shown


def paint_area(doc, scene, area, key, seed=None, engine=None, settings=None):
    """The photo repainted by FLUX.2 Klein with a new sky or water `key` (workbench.landscape
    catalogs), the document's size; `area_image` keeps only that area."""
    from ..prompting import klein_text
    from . import jobs, klein_edit
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    x, y, w, h = scene.rect
    size = plan.klein_size(w, h)
    with _krita.scratch() as folder:
        names = [_krita.upload(engine, _krita.scaled(scene.original, *size), folder, "landscape",
                               "image")]
    words = ls.look(area, key).words
    instruction = (klein_text.sky_instruction(words) if area == "sky"
                   else klein_text.water_instruction(words))
    return klein_edit._run(engine, settings, seed, 4, instruction, size, names, (w, h), None)


def _alpha(scene, area):
    """A new sky's or water's alpha: the area's mask with its soft edge (inside it for the
    sky: the cables stay crisp)."""
    return _soft(scene, scene.masks[area], inside=area == "sky")


def area_image(scene, area, painted):
    """Only the sky or the water of `painted` (Klein's picture or a photo already placed), its
    alpha the area's soft mask: what the New sky / New water layer holds (cut again when the
    mask changes)."""
    w, h = scene.rect[2], scene.rect[3]
    if area == "sky" and scene.extra.get("sky_gaps") is not None:
        painted = _without_cables(scene, painted)
    if area == "sky" and scene.original is not None:
        return _sky_layer(scene, painted)
    image = painted.convertToFormat(QImage.Format_ARGB32)
    image.setAlphaChannel(nodes.gray_image(_alpha(scene, area), w, h))
    return image.convertToFormat(QImage.Format_ARGB32)


def _without_cables(scene, painted):
    """`painted` (Klein's sky keeps the cables it was shown) filled from the new sky around it
    where the analysis found a cable in the sky (smooth.fill, no model), a little wider: Klein
    draws them a pixel or two off."""
    from . import smooth
    w, h = scene.rect[2], scene.rect[3]
    gaps = scene.extra["sky_gaps"]
    if not any(nodes.gray_bytes(gaps)):
        return painted
    wide = nodes.blurred(gaps, max(2, max(w, h) // CABLE_MARGIN)).convertToFormat(
        QImage.Format_Grayscale8)
    holes = nodes.gray_image(nodes.gray_bytes(wide).translate(bytes([0] + [255] * 255)), w, h)
    return smooth.fill(painted.convertToFormat(QImage.Format_ARGB32), holes)


def _sky_layer(scene, painted):
    """The New sky layer with a clean edge: well inside the sky the new sky; in a band around
    its edge each pixel is part old sky as much as its colour is the old sky's near it rather
    than the trees' or the cables' (face_parts.edge_matte), and only that part is traded for the
    new sky (landscape.sky_fringe). A soft mask alone left a light fringe of the old sky around
    tree tops and cables, and blue gaps between the leaves."""
    w, h = scene.rect[2], scene.rect[3]
    sky = scene.masks["sky"].convertToFormat(QImage.Format_Grayscale8)
    reach = max(2, max(w, h) // FRINGE)
    spread = nodes.gray_bytes(nodes.blurred(sky, reach))
    core = bytes(255 if s >= 250 else 0 for s in spread)
    band = bytes(255 if s and not c else 0 for s, c in zip(spread, core))
    outside = bytes(255 if m < 128 else 0 for m in nodes.gray_bytes(sky))
    original = scene.original.convertToFormat(QImage.Format_ARGB32)
    old = bytearray(nodes.bgra_bytes(nodes.masked_mean(original, nodes.gray_image(core, w, h),
                                                       2 * reach)))
    rest = nodes.bgra_bytes(nodes.masked_mean(original, nodes.gray_image(outside, w, h),
                                              2 * reach))
    pixels = nodes.bgra_bytes(original)
    sides = bytearray(old)  # what the matte compares the pixel with
    for i in range(w * h):  # too little known near on one side: the soft mask decides, and the
        k = 4 * i           # new sky goes over the pixel as it is (no colour traded)
        if old[k + 3] < FRINGE_KNOWN or rest[k + 3] < FRINGE_KNOWN:
            sides[k:k + 4] = rest[k:k + 4]  # alike: edge_matte keeps the soft mask
            old[k:k + 4] = pixels[k:k + 4]  # pixel + new - pixel: the new sky itself
    matte = fp.edge_matte(pixels, bytes(sides), rest, _alpha(scene, "sky"), band)
    new = nodes.bgra_bytes(painted.convertToFormat(QImage.Format_ARGB32))
    layer = ls.sky_fringe(pixels, new, bytes(old), matte, core)
    return QImage(layer, w, h, w * 4, QImage.Format_ARGB32).copy()


def placed_photo(scene, area, photo):
    """The user's own photo of a sky or a water, covering the area's box (kept in proportion,
    centred, cropped), on a document-sized picture: give it to `area_image`."""
    w, h = scene.rect[2], scene.rect[3]
    box = segment.mask_bbox(scene.masks[area])
    canvas = QImage(w, h, QImage.Format_ARGB32)
    canvas.fill(0)
    if box is None or photo.isNull():
        return canvas
    bx, by, bw, bh = box
    scale = max(bw / photo.width(), bh / photo.height())
    pw, ph = max(1, round(photo.width() * scale)), max(1, round(photo.height() * scale))
    scaled = _krita.scaled(photo.convertToFormat(QImage.Format_ARGB32), pw, ph)
    painter = QPainter(canvas)
    painter.drawImage(bx - (pw - bw) // 2, by - (ph - bh) // 2, scaled)
    painter.end()
    return canvas


def photo_warmth(photo):
    """The light a photo of a sky gives the rest of the photo (Match the light)."""
    small = _krita.scaled(photo.convertToFormat(QImage.Format_ARGB32), 32, 32)
    data = nodes.bgra_bytes(small)
    n = len(data) // 4
    mean = (sum(data[2::4]) / n, sum(data[1::4]) / n, sum(data[0::4]) / n)
    return ls.warmth_of(mean)


def compare(doc, original):
    group = find_group(doc)
    if group is None:
        return False
    group.setVisible(not original)
    doc.refreshProjection()
    return True


def commit(doc, scene):
    """Bake the preview into one "Retouched landscape" layer (the whole picture as retouched)
    and remove the masks and the preview; None without a preview."""
    group = find_group(doc)
    if group is None:
        return None
    masks = _masks_group(doc)
    if masks is not None:
        masks.setVisible(False)
    group.setVisible(True)
    x, y, w, h = scene.rect
    with preview.hidden(doc):
        doc.refreshProjection()
        doc.waitForDone()
        image = doc.projection(x, y, w, h).convertToFormat(QImage.Format_ARGB32)
    group.remove()
    if masks is not None:
        masks.remove()
    _BUILT.pop(id(doc), None)
    layer = nodes.new_paint_layer(doc, RETOUCHED)
    doc.rootNode().addChildNode(layer, None)
    layer.setPixelData(QByteArray(nodes.bgra_bytes(image)), x, y, w, h)
    doc.refreshProjection()
    return layer


def discard(doc):
    removed = False
    for node in (find_group(doc), _masks_group(doc)):
        if node is not None:
            node.remove()
            removed = True
    _BUILT.pop(id(doc), None)
    if removed:
        doc.refreshProjection()
    return removed
