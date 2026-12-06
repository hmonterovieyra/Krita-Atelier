"""Portrait: find the faces, the parts of the chosen one, show them as masks the user retouches,
preview every change, then apply them to the face or discard them.

1. `analyze`: SAM 3.1 finds the faces; each is eligible or too small (workbench.face_parts).
2. `find_parts`: SAM looks for eyes, eyebrows, nose and lips on an enlarged crop of the face
   (what stands outside its zone is dropped), and for the person's skin around the face (neck and
   chest too; inside the eyes and the mouth only what is clearly not skin is left out). Every mask
   lives in one rect of the document.
   Below each eye an oval where dark circles are ("under_eyes"); "heal" starts empty: the user
   paints the spots and moles to heal on it.
3. `show_masks`: one coloured layer per part ("Atelier face N masks"), retouched with the brush
   and the eraser (`edit_mask`); `read_masks` takes them back.
4. `apply`: the preview, one pass-through group ("Atelier face N") with the healed spots at
   its bottom (filled from the skin around them, no AI), a filter layer per control, the skin
   tone and the lip colour, built once and then only changed, so the sliders
   move the face live. It leaves the photo as it is.
5. `commit` bakes the preview into one "Retouched face" layer and removes the masks and the
   preview; `discard` removes them.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from dataclasses import dataclass, field, replace

from krita import Selection
from PyQt5.QtCore import QByteArray, QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter

from ..comfyui import workflows as wf
from ..vision import detect, segment
from ..workbench import face_parts as fp
from ..workbench import nodes
from . import _krita, mark, mask_io, plan, preview, smooth

GROUP = "Atelier face {number}"
MASKS = "Atelier face {number} masks"
RETOUCHED = "Retouched face"  # export_names.GENERATED_LAYERS
MASK_LAYER = "Mask: {part}"
MASK_OPACITY = 128
CROP_SIDE = 768  # the face crop is enlarged to this long side for SAM to see its parts
CROP_MARGIN = 0.15  # around the face box, a share of its long side
PART_LIMIT = 4
FACE_LIMIT = 20
FEATHER = 3  # the masks are blurred at this scale: a soft edge
SKIN_KEEP_OUT = 6  # eyes, eyebrows and lips are grown at this scale and left out of the skin's
# own sliders (smoothing, warmth, brightness); the skin tone and the lips reach them
TONE_SAMPLE = 96  # long side the mean colours are read at
TONE_SIDE = 1024  # the region around the face is enlarged to this long side for SAM's "skin"
TONE_LIMIT = 6
TONE_GROW = 150  # the person's skin is grown by the face side / this (to the hairline)
TONE_COLOUR, TONE_LIGHT = "Skin tone colour", "Skin tone lightness"
TONE_REAL = "Skin tone (realistic)"
LIPS_COLOUR, LIPS_LIGHT = "Lips tint colour", "Lips tint lightness"
EYES_COLOUR = "Eyes colour tint"
IRIS_BLUR = 120  # the iris mask is blurred at the face side / this before it is cut again
TEETH_MIN_SHARE = 0.04
# Each part's edge softness: the face side / this (lips widest: a strong colour shows its edge;
# eyes and teeth finest: their colour must not reach the lids or the lips).
EDGES = {"lips": 60, "nose": 60, "eyebrows": 120, "eyes": 160, "teeth": 160, "skin": 60,
         "under_eyes": 30}  # dark circles have no edge: a wide fade
HEALED = "Healed spots"
MATTE_SIDE = 400  # the edges are worked out with the face this big (then grown back)
MATTE_REACH = 3  # the band where colour decides reaches this many edges outside the mask (only
# the skin: a pale lower lip is skin-coloured, so by colour the lips spilled onto the chin)
MATTE_MEANS = 4  # the colours around are averaged over this many edges
LIFT_BLUR = 40  # the shading under the eyes: the photo blurred at face side / this
LIFT_FROM = 1.2  # the cheek's shading is read this many ovals' heights below
HEAL_GROW = 2  # the painted spots are grown at this scale: a tight stroke leaves a dark rim
HEAL_SEED = 7  # the grain put back over the healed spots  # light pixels in the mouth's oval needed to say the teeth show
REAL_SAMPLE = 2  # every this many pixels are read for the colour bands
REAL_INNER = 6  # Klein's skin is read this far inside the mask: its face moved a little
REAL_TRIM = (0.05, 0.02)  # darkest and lightest shares of Klein's skin left out (hair, glare)
NAMES = {"skin": "Skin", "nose": "Nose", "lips": "Lips", "teeth": "Teeth", "eyebrows": "Eyebrows",
         "eyes": "Eyes", "heal": "Spots", "under_eyes": "Under the eyes"}


@dataclass
class Parts:
    face: fp.Face
    rect: tuple  # x, y, width, height of every mask in the document
    masks: dict  # part -> Grayscale8 QImage of the rect's size
    original: QImage = None  # the rect of the photo before any retouch
    skin_rgb: tuple = None  # mean colours before any retouch (the tones start from them)
    lips_rgb: tuple = None
    version: int = 0  # grows when the masks are read back
    extra: dict = field(default_factory=dict)


def layer_name(part, control):
    return f"{NAMES[part]} {control}"


def analyze(doc, engine=None, settings=None):
    """[(Face, its mask at document size)], left to right."""
    engine, settings = _krita.defaults(engine, settings)
    with preview.hidden(doc):
        canvas = detect._canvas(doc)
    with _krita.scratch() as folder:
        image, _size = segment.upload_canvas(engine, canvas, folder, "portrait")
    found = detect.segment_concepts(engine, image, ["face"], (doc.width(), doc.height()),
                                    settings.timeout, limit=FACE_LIMIT)["face"]
    masks = {tuple(obj.bbox): obj.mask for obj in found}
    return [(face, masks[face.box]) for face in fp.faces(masks)]


def _crop(doc, box):
    x, y, w, h = box
    margin = round(CROP_MARGIN * max(w, h))
    cx, cy = max(0, x - margin), max(0, y - margin)
    return (cx, cy, min(doc.width(), x + w + margin) - cx, min(doc.height(), y + h + margin) - cy)


def _union(images, width, height):
    out = QImage(width, height, QImage.Format_RGB32)
    out.fill(0)
    painter = QPainter(out)
    painter.setCompositionMode(QPainter.CompositionMode_Lighten)
    for image in images:
        painter.drawImage(0, 0, image.convertToFormat(QImage.Format_RGB32))
    painter.end()
    return out.convertToFormat(QImage.Format_Grayscale8)


def _placed(image, at, rect):
    """`image` (Grayscale8) whose top-left is document point `at`, inside a rect-sized mask."""
    out = QImage(rect[2], rect[3], QImage.Format_RGB32)
    out.fill(0)
    painter = QPainter(out)
    painter.drawImage(at[0] - rect[0], at[1] - rect[1], image.convertToFormat(QImage.Format_RGB32))
    painter.end()
    return out.convertToFormat(QImage.Format_Grayscale8)


def _hidden_retouch(doc, number):
    """The canvas without this face's preview, masks and the Detect preview."""
    hidden = [node for node in (find_group(doc, number), _masks_group(doc, number))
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


def find_parts(doc, face, engine=None, settings=None):
    """The parts SAM finds in `face` and the person's skin, as masks of one rect."""
    engine, settings = _krita.defaults(engine, settings)
    crop = cx, cy, cw, ch = _crop(doc, face.box)
    scale = CROP_SIDE / max(cw, ch)
    bw, bh = max(1, round(cw * scale)), max(1, round(ch * scale))
    canvas = _hidden_retouch(doc, face.number)
    big = _krita.scaled(canvas.copy(*crop), bw, bh)
    with _krita.scratch() as folder:
        image, _size = segment.upload_canvas(engine, big, folder, "portrait")
    concepts = [c for part in fp.SAM_PARTS for c in fp.CONCEPTS[part]]
    found = detect.segment_concepts(engine, image, concepts, (bw, bh), settings.timeout,
                                    limit=PART_LIMIT)
    masks, boxes = {}, {}
    for part in fp.SAM_PARTS:
        kept = []
        for obj in (o for c in fp.CONCEPTS[part] for o in found.get(c, [])):
            x, y, w, h = obj.bbox
            in_doc = (cx + x / scale, cy + y / scale, w / scale, h / scale)
            if fp.in_zone(part, in_doc, face.box):
                kept.append(obj.mask)
                boxes.setdefault(part, []).append(tuple(v / scale for v in obj.bbox))
        if kept:
            masks[part] = _krita.scaled(_union(kept, bw, bh), cw, ch).convertToFormat(
                QImage.Format_Grayscale8)
    parsed = _parsed(engine, settings, image, bw, bh)
    if parsed is not None:  # the parser's verdict on its parts, a part it did not find included
        for part in fp.PARSER_CLASSES:
            masks.pop(part, None)
            boxes.pop(part, None)
        for part, (mask, part_boxes) in parsed.items():
            masks[part] = _krita.scaled(nodes.gray_image(mask, bw, bh), cw, ch).convertToFormat(
                QImage.Format_Grayscale8)
            boxes[part] = [tuple(v / scale for v in box) for box in part_boxes]
    skin_rgb = _mean_colour(canvas.copy(*crop), masks["skin"]) if "skin" in masks else None
    teeth = _teeth(canvas.copy(*crop), boxes.get("lips", []), skin_rgb)
    if teeth is not None:
        masks["teeth"] = teeth
    if "lips" in masks:  # SAM's lips hold an open mouth: the teeth would take the lip colour
        lips = nodes.gray_bytes(masks["lips"])
        mouth = fp.not_skin(nodes.bgra_bytes(canvas.copy(*crop)), lips, skin_rgb or (128, 128, 128))
        masks["lips"] = nodes.gray_image(bytes(min(l, 255 - m) for l, m in zip(lips, mouth)),
                                         cw, ch)
    lips_rgb = _mean_colour(canvas.copy(*crop), masks["lips"]) if "lips" in masks else None
    under = _under_eyes(boxes.get("eyes", []), masks, cw, ch)
    if under is not None:
        masks["under_eyes"] = under
    rect, skin = crop, masks.get("skin")
    if "skin" in masks:
        person = _person_skin(doc, canvas, face, crop, masks, boxes, skin_rgb, engine, settings)
        if person is not None:
            tone_rect, skin = person
            rect = fp.union_rect(crop, tone_rect)
            skin = _placed(skin, tone_rect, rect)
        else:
            skin = _placed(skin, crop, rect)
    placed = {part: _placed(mask, crop, rect) for part, mask in masks.items() if part != "skin"}
    if skin is not None:
        placed["skin"] = skin
    return Parts(face, rect, placed, canvas.copy(*rect), skin_rgb, lips_rgb)


def _parsed(engine, settings, image, width, height):
    """The parts Krita Atelier's face parser finds in the uploaded crop (face_parts.parsed_parts),
    or None when ComfyUI does not have it or it fails (SAM's parts stay). On a real photo SAM
    found no eyes, eyebrows or nose where the parser found all of them, and drew "lips" around an
    eye where the mouth was out of the picture: the parser's verdict wins for its parts."""
    has_node = getattr(engine, "has_node", None)
    if has_node is None or not has_node(wf.FACE_PARSE_NODE):
        return None
    try:
        labels = _krita.run_image(engine, wf.face_parse(image), settings, width, height)
    except Exception:  # noqa: BLE001 - an optional refinement: SAM's parts are used as they are
        return None
    gray = labels.convertToFormat(QImage.Format_Grayscale8)
    return fp.parsed_parts(bytes(nodes.gray_bytes(gray)), width, height)


def _teeth(region, lip_boxes, skin_rgb):
    """The teeth when they show: the light, colourless pixels inside the mouth's oval (spots
    smaller than a few pixels left out); None when there are almost none."""
    if not lip_boxes or skin_rgb is None:
        return None
    w, h = region.width(), region.height()
    mouth = QImage(w, h, QImage.Format_RGB32)
    mouth.fill(0)
    painter = QPainter(mouth)
    painter.setPen(Qt.NoPen)
    painter.setBrush(Qt.white)
    for x, y, bw, bh in lip_boxes:
        painter.drawEllipse(QRectF(x, y, bw, bh))
    painter.end()
    inside = nodes.gray_bytes(mouth)
    found = fp.whites(nodes.bgra_bytes(region), inside, skin_rgb)
    if found.count(255) < TEETH_MIN_SHARE * max(1, inside.count(255)):
        return None
    teeth = nodes.gray_bytes(nodes.blurred(nodes.gray_image(found, w, h), 2)).translate(
        bytes(0 if v < 90 else 255 for v in range(256)))  # no lone specks of light
    return nodes.gray_image(teeth, w, h)


def _under_eyes(eye_boxes, masks, w, h):
    """The ovals below the eyes (face_parts.under_eye_boxes), without the eyes themselves and,
    when SAM found the skin, only on it; None without eyes."""
    if not eye_boxes:
        return None
    oval = QImage(w, h, QImage.Format_RGB32)
    oval.fill(0)
    painter = QPainter(oval)
    painter.setPen(Qt.NoPen)
    painter.setBrush(Qt.white)
    for box in fp.under_eye_boxes(eye_boxes):
        painter.drawEllipse(QRectF(*box))
    painter.end()
    under = nodes.gray_bytes(oval)
    if "eyes" in masks:
        eyes = nodes.gray_bytes(nodes.blurred(masks["eyes"], SKIN_KEEP_OUT)).translate(
            bytes([255] + [0] * 255))
        under = bytes(map(min, under, eyes))
    if "skin" in masks:
        under = bytes(map(min, under, nodes.gray_bytes(masks["skin"])))
    return nodes.gray_image(under, w, h) if any(under) else None


def _covered(mask, box):
    """Share of `box` (x, y, w, h in the mask's pixels) the mask covers."""
    x, y, w, h = (max(0, round(v)) for v in box)
    data = nodes.gray_bytes(mask.copy(x, y, max(1, w), max(1, h)))
    return sum(1 for v in data if v >= 128) / max(1, len(data))


def _person_skin(doc, canvas, face, crop, masks, boxes, skin_rgb, engine, settings):
    """(rect, mask) of the person's skin around the face (neck, ears, chest), grown a little to
    the hairline, without what is clearly not skin inside the eyes and the mouth (whites, teeth,
    pupils: workbench.face_parts.not_skin); None when SAM finds no skin clearly theirs."""
    rect = rx, ry, rw, rh = fp.tone_region(face.box, doc.width(), doc.height())
    scale = TONE_SIDE / max(rw, rh)
    bw, bh = max(1, round(rw * scale)), max(1, round(rh * scale))
    big = _krita.scaled(canvas.copy(*rect), bw, bh)
    with _krita.scratch() as folder:
        image, _size = segment.upload_canvas(engine, big, folder, "portrait")
    found = detect.segment_concepts(engine, image, ["skin"], (bw, bh), settings.timeout,
                                    limit=TONE_LIMIT)["skin"]
    fx, fy, fw, fh = face.box
    face_big = ((fx - rx) * scale, (fy - ry) * scale, fw * scale, fh * scale)
    pick = fp.pick_skin([obj.bbox for obj in found], [_covered(obj.mask, face_big)
                                                       for obj in found], face_big)
    if pick is None:
        return None
    cx, cy, cw, ch = crop
    grow = max(2, round(min(fw, fh) / TONE_GROW))  # SAM's skin stops short of the hairline
    skin = nodes.gray_bytes(nodes.blurred(_krita.scaled(found[pick].mask, rw, rh), grow)).translate(
        bytes(0 if v < 40 else 255 for v in range(256)))
    region = QImage(cw, ch, QImage.Format_RGB32)
    region.fill(0)
    painter = QPainter(region)
    painter.setPen(Qt.NoPen)
    painter.setBrush(Qt.white)
    for x, y, w, h in boxes.get("lips", []):
        painter.drawEllipse(QRectF(x, y, w, h))
    if "eyes" in masks:
        painter.setCompositionMode(QPainter.CompositionMode_Lighten)
        painter.drawImage(0, 0, masks["eyes"].convertToFormat(QImage.Format_RGB32))
    painter.end()
    out = fp.not_skin(nodes.bgra_bytes(canvas.copy(*crop)), nodes.gray_bytes(region),
                      skin_rgb or (128, 128, 128))
    keep = nodes.gray_bytes(_placed(nodes.gray_image(out, cw, ch), (cx, cy), rect)).translate(
        bytes([255] + [0] * 255))
    return rect, nodes.gray_image(bytes(map(min, skin, keep)), rw, rh)


def _mean_colour(region, mask):
    """The mean colour under the mask, read on a small copy (it is an average)."""
    side = max(region.width(), region.height())
    w = max(1, round(region.width() * TONE_SAMPLE / side))
    h = max(1, round(region.height() * TONE_SAMPLE / side))
    return fp.mean_colour(nodes.bgra_bytes(_krita.scaled(region, w, h)),
                          nodes.gray_bytes(_krita.scaled(mask, w, h)))


# -- the masks as layers ----------------------------------------------------------------------

def _masks_group(doc, number):
    name = MASKS.format(number=number)
    return next((node for node in nodes.top_level(doc) if node.name() == name), None)


def _mask_image(parts, part):
    """The part's colour, its mask as alpha: what its mask layer holds in the rect."""
    w, h = parts.rect[2], parts.rect[3]
    image = QImage(w, h, QImage.Format_ARGB32)
    image.fill(QColor(*fp.MASK_COLOURS[part]))
    mask = parts.masks.get(part)
    if mask is None:
        mask = QImage(w, h, QImage.Format_Grayscale8)
        mask.fill(0)
    image.setAlphaChannel(mask)
    return image.convertToFormat(QImage.Format_ARGB32)


def show_masks(doc, parts):
    """One coloured layer per part, every part even when SAM found nothing (it can be painted),
    in the "Atelier face N masks" group on top; shown. Returns the group."""
    number = parts.face.number
    group = _masks_group(doc, number)
    if group is None:
        group = nodes.add_group(doc, doc.rootNode(), MASKS.format(number=number))
        x, y, w, h = parts.rect
        for part in reversed(fp.PARTS):  # eyes on top, skin at the bottom of the group
            layer = nodes.new_paint_layer(doc, MASK_LAYER.format(part=part))
            group.addChildNode(layer, None)
            layer.setPixelData(QByteArray(nodes.bgra_bytes(_mask_image(parts, part))), x, y, w, h)
            layer.setOpacity(MASK_OPACITY)
    group.setVisible(True)  # never moved: Krita empties a group taken out and put back
    doc.refreshProjection()
    return group


def set_masks_visible(doc, number, visible):
    group = _masks_group(doc, number)
    if group is not None:
        group.setVisible(visible)
        doc.refreshProjection()
    return group is not None


def read_masks(doc, parts):
    """The parts as the user left the mask layers (painted or erased): their alpha is the mask;
    a part whose layer is empty is gone. The same parts when there are no mask layers."""
    group = _masks_group(doc, parts.face.number)
    if group is None:
        return parts
    x, y, w, h = parts.rect
    layers = {child.name(): child for child in group.childNodes()}
    masks = {}
    for part in fp.PARTS:
        layer = layers.get(MASK_LAYER.format(part=part))
        if layer is None:
            continue
        alpha = mask_io.alpha(layer, (x, y, w, h))
        if any(alpha):
            masks[part] = nodes.gray_image(alpha, w, h)
    return replace(parts, masks=masks, version=parts.version + 1)


def edit_mask(app, doc, parts, part, mode="add"):
    """Show the masks, make this part's mask layer the active one and take the brush in its
    colour; `mode` as mark.activate_colour (add, erase, soften). Returns what the brush could
    do (mark.activate_colour)."""
    layer = mask_layer(doc, parts, part)
    doc.setActiveNode(layer)
    return mark.activate_colour(app, doc, fp.MASK_COLOURS[part], mode)


def mask_layer(doc, parts, part):
    """The part's mask layer, the masks shown."""
    group = show_masks(doc, parts)
    return next(child for child in group.childNodes()
                if child.name() == MASK_LAYER.format(part=part))


# -- the preview ------------------------------------------------------------------------------

def find_group(doc, number):
    name = GROUP.format(number=number)
    return next((node for node in nodes.top_level(doc) if node.name() == name), None)


def _soft(mask, scale=FEATHER):
    return nodes.gray_bytes(nodes.blurred(mask, scale))


def _feather(parts, part):
    """How soft a part's edge is, a share of the face (EDGES): a fixed 3 px left a hard line
    around strongly coloured lips on a large face."""
    side = min(parts.face.box[2], parts.face.box[3])
    return max(FEATHER, round(side / EDGES.get(part, 100)))


_masked_mean = nodes.masked_mean


def _matte(parts, part, mask):
    """The part's soft edge that follows the photo: well inside the mask full, far outside
    nothing, and in between each pixel as much as its colour is the part's around it rather than
    the surroundings' (face_parts.edge_matte), so hair strands stay out, skin between them and
    past SAM's edge goes in, and no band of half-changed skin shows. Worked out on a smaller copy
    of the rect and grown back. One byte per pixel of the rect; cached per version of the masks."""
    key = ("matte", part, parts.version)
    if key in parts.extra:
        return parts.extra[key]
    w, h = parts.rect[2], parts.rect[3]
    side = min(parts.face.box[2], parts.face.box[3])
    factor = max(1, side // MATTE_SIDE)
    sw, sh = max(1, w // factor), max(1, h // factor)
    photo = _krita.scaled(parts.original, sw, sh).convertToFormat(QImage.Format_ARGB32)
    small = _krita.scaled(mask, sw, sh).convertToFormat(QImage.Format_Grayscale8)
    reach = max(2, round(side / factor / EDGES.get(part, 100)))
    near = nodes.gray_bytes(nodes.blurred(small, reach))
    far = nodes.gray_bytes(nodes.blurred(small, MATTE_REACH * reach))
    core = bytes(255 if v >= 240 else 0 for v in near)
    outside = bytes(255 if v == 0 else 0 for v in far)
    band = bytes(0 if c or o else 255 for c, o in zip(core, outside))
    inside_mean = _masked_mean(photo, nodes.gray_image(core, sw, sh), MATTE_MEANS * reach)
    outside_mean = _masked_mean(photo, nodes.gray_image(outside, sw, sh), MATTE_MEANS * reach)
    inner, outer = bytearray(nodes.bgra_bytes(inside_mean)), nodes.bgra_bytes(outside_mean)
    for i in range(sw * sh):  # a side with nothing known near: alike, the soft mask decides
        if inner[4 * i + 3] < 8 or outer[4 * i + 3] < 8:
            inner[4 * i:4 * i + 4] = outer[4 * i:4 * i + 4]
    matte = fp.edge_matte(nodes.bgra_bytes(photo), bytes(inner), outer, near, band)
    soft = nodes.blurred(nodes.gray_image(matte, sw, sh), 2) if factor == 1 else \
        nodes.gray_image(matte, sw, sh)
    grown = _krita.scaled(soft, w, h).convertToFormat(QImage.Format_Grayscale8)
    parts.extra[key] = nodes.gray_bytes(nodes.blurred(grown, 2))
    return parts.extra[key]


def _faded_skin(parts):
    """The skin for a new tone: its edge with the hair and the background by colour (_matte); a
    fade from the mask's edge left a band of the old tone at the hairline."""
    return _matte(parts, "skin", parts.masks["skin"])


def _selection_of(parts, mask, soft=None, part=None):
    x, y, w, h = parts.rect
    sel = Selection()
    if soft is None:
        soft = _soft(mask, _feather(parts, part))
    sel.setPixelData(QByteArray(soft), x, y, w, h)
    return sel


def _skin_alone(parts):
    """The skin for its own sliders: without the eyes, the eyebrows and the lips (grown)."""
    w, h = parts.rect[2], parts.rect[3]
    others = [parts.masks[p] for p in ("eyes", "eyebrows", "lips") if p in parts.masks]
    if not others:
        return parts.masks["skin"]
    out = nodes.gray_bytes(nodes.blurred(_union(others, w, h), SKIN_KEEP_OUT)).translate(
        bytes([255] + [0] * 255))
    return nodes.gray_image(bytes(map(min, nodes.gray_bytes(parts.masks["skin"]), out)), w, h)


def _part_mask(parts, part):
    return _skin_alone(parts) if part == "skin" else parts.masks[part]


def _expected(parts):
    names = {layer_name(part, control) for part in parts.masks for control in fp.controls(part)}
    if "skin" in parts.masks:
        names |= {TONE_COLOUR, TONE_LIGHT, TONE_REAL}
    if "lips" in parts.masks:
        names |= {LIPS_COLOUR, LIPS_LIGHT}
    if "eyes" in parts.masks:
        names.add(EYES_COLOUR)
    if "heal" in parts.masks:
        names.add(HEALED)
    return names


def _iris(parts):
    """Where an eye colour goes: the dark of the eyes, iris and pupil (Color mode keeps the
    pupil dark), not their whites nor the lids; the thin dark lashes left out (a blur that the
    round iris survives and a line of lashes does not)."""
    w, h = parts.rect[2], parts.rect[3]
    dark = fp.iris(nodes.bgra_bytes(parts.original), nodes.gray_bytes(parts.masks["eyes"]),
                   parts.skin_rgb or (128, 128, 128))
    scale = max(2, round(min(parts.face.box[2], parts.face.box[3]) / IRIS_BLUR))
    filled = nodes.gray_bytes(nodes.blurred(nodes.gray_image(dark, w, h), scale)).translate(
        bytes(0 if v < 150 else 255 for v in range(256)))
    return nodes.gray_image(filled, w, h)


def _tint_layers(doc, group, parts, part, colour_name, light_name):
    colour = nodes.new_paint_layer(doc, colour_name)
    group.addChildNode(colour, None)
    nodes.style(colour, "color")
    colour.setVisible(False)
    soft = _faded_skin(parts) if part == "skin" else None
    light = doc.createFilterLayer(light_name, nodes.configured_filter("levels", {}),
                                  _selection_of(parts, parts.masks[part], soft, part))
    group.addChildNode(light, None)
    light.setVisible(False)


def _build(doc, parts):
    masks = _masks_group(doc, parts.face.number)
    above = None
    if masks is not None:  # the preview goes right under the masks, which stay on top of it
        siblings = nodes.top_level(doc)
        index = next(i for i, node in enumerate(siblings) if node.name() == masks.name())
        above = siblings[index - 1] if index else None
    group = nodes.add_group(doc, doc.rootNode(), GROUP.format(number=parts.face.number),
                            above=above)
    group.setPassThroughMode(True)
    group.setVisible(False)  # built hidden: Krita recomputes the image once, when it is shown
    side = min(parts.face.box[2], parts.face.box[3])
    for part in fp.PARTS:
        if part not in parts.masks:
            continue
        _krita.breathe()  # each part's layers take a while to make on a large photo
        if part == "heal":  # at the bottom: every other change acts on the healed skin
            healed = nodes.new_paint_layer(doc, HEALED)
            group.addChildNode(healed, None)
            x, y, w, h = parts.rect
            healed.setPixelData(QByteArray(nodes.bgra_bytes(healed_spots(parts))), x, y, w, h)
        if part == "skin":  # the tone first: the skin's own sliders then act on it
            _tint_layers(doc, group, parts, "skin", TONE_COLOUR, TONE_LIGHT)
            real = nodes.new_paint_layer(doc, TONE_REAL)
            group.addChildNode(real, None)
            real.setVisible(False)
        if part == "lips":
            _tint_layers(doc, group, parts, "lips", LIPS_COLOUR, LIPS_LIGHT)
        if part == "eyes":
            tint = nodes.new_paint_layer(doc, EYES_COLOUR)
            group.addChildNode(tint, None)
            nodes.style(tint, "color")
            tint.setVisible(False)
        selection = _selection_of(parts, _part_mask(parts, part), part=part)
        for layer in fp.layers(part, {}, side):
            if layer.filter is None:  # a painted layer: under the eyes lifted
                node = nodes.new_paint_layer(doc, layer_name(part, layer.control))
                group.addChildNode(node, None)
                x, y, w, h = parts.rect
                node.setPixelData(QByteArray(nodes.bgra_bytes(lifted(parts))), x, y, w, h)
                node.setVisible(False)
                continue
            node = doc.createFilterLayer(layer_name(part, layer.control),
                                         nodes.configured_filter(layer.filter, layer.properties),
                                         selection.duplicate())
            group.addChildNode(node, None)
    group.setVisible(True)
    return group


def healed_spots(parts):
    """The spots painted on the heal mask filled from the skin around them (the push-pull fill
    of Smooth artifacts, every pixel outside the spots a source) with the skin's grain put back:
    an ARGB32 image of the rect, transparent but over the spots (a soft edge)."""
    w, h = parts.rect[2], parts.rect[3]
    out = QImage(w, h, QImage.Format_ARGB32)
    out.fill(Qt.transparent)
    spots = nodes.gray_bytes(nodes.blurred(parts.masks["heal"], HEAL_GROW)).translate(
        bytes([0] + [255] * 255))
    rows = [y for y in range(h) if any(spots[y * w:(y + 1) * w])]
    if not rows:
        return out
    cols = [x for x in range(w) if any(spots[x::w])]
    pad = max(16, (rows[-1] - rows[0]) // 2, (cols[-1] - cols[0]) // 2)
    x0, y0 = max(0, cols[0] - pad), max(0, rows[0] - pad)
    x1, y1 = min(w, cols[-1] + pad + 1), min(h, rows[-1] + pad + 1)
    photo = parts.original.copy(x0, y0, x1 - x0, y1 - y0)
    mask = nodes.gray_image(spots, w, h).copy(x0, y0, x1 - x0, y1 - y0)
    filled, _grain = smooth.with_grain(photo, smooth.fill(photo, mask, smooth_sources=False),
                                       HEAL_SEED)
    piece = filled.convertToFormat(QImage.Format_ARGB32)
    piece.setAlphaChannel(nodes.blurred(mask, HEAL_GROW).convertToFormat(
        QImage.Format_Grayscale8))
    painter = QPainter(out)
    painter.drawImage(x0, y0, piece)
    painter.end()
    return out


def _with_healed(parts):
    """The rect of the photo with the healed spots on it (what the lift starts from)."""
    if "heal" not in parts.masks:
        return parts.original
    key = ("healed", parts.version)
    if key not in parts.extra:
        base = parts.original.convertToFormat(QImage.Format_ARGB32)
        painter = QPainter(base)
        painter.drawImage(0, 0, healed_spots(parts))
        painter.end()
        parts.extra[key] = base
    return parts.extra[key]


def lifted(parts):
    """Under the eyes, the photo with the cheek's shading (face_parts.lift): the blurred photo
    read an oval's height and a little below stands in for the blurred photo, so dark circles,
    their colour and the shadow of the bags go and the skin's detail stays. ARGB32 of the rect,
    transparent but under the eyes (a wide soft edge)."""
    w, h = parts.rect[2], parts.rect[3]
    out = QImage(w, h, QImage.Format_ARGB32)
    out.fill(Qt.transparent)
    mask = nodes.gray_bytes(parts.masks["under_eyes"])
    rows = [y for y in range(h) if any(mask[y * w:(y + 1) * w])]
    if not rows:
        return out
    cols = [x for x in range(w) if any(mask[x::w])]
    side = min(parts.face.box[2], parts.face.box[3])
    blur = max(2, round(side / LIFT_BLUR))
    drop = round(LIFT_FROM * (rows[-1] - rows[0] + 1))  # the ovals side by side: one's height
    x0, y0 = max(0, cols[0] - blur), max(0, rows[0] - blur)
    x1, y1 = min(w, cols[-1] + blur + 1), min(h - drop, rows[-1] + blur + 1)  # the cheek in
    if y1 <= y0:
        return out
    base = _with_healed(parts).convertToFormat(QImage.Format_ARGB32)
    bw, bh = x1 - x0, y1 - y0
    piece = base.copy(x0, y0, bw, bh)
    region = bytes(m for y in range(y0, y1) for m in mask[y * w + x0:y * w + x1])
    # the shading under the eye from its own pixels (the dark lashes and the eye left out), the
    # cheek's from the plain blurred photo below
    low = _masked_mean(piece, nodes.gray_image(region, bw, bh), blur)
    ref = nodes.blurred(base.copy(x0, y0 + drop, bw, bh), blur).convertToFormat(
        QImage.Format_ARGB32)
    # every pixel lifted, the layer's alpha alone blends it in: lifting only inside the jagged
    # edge left by the eye's mask drew a light line under the lashes
    done = fp.lift(nodes.bgra_bytes(piece), nodes.bgra_bytes(low), nodes.bgra_bytes(ref),
                   b"\xff" * (bw * bh))
    image = QImage(done, bw, bh, bw * 4, QImage.Format_ARGB32).copy()
    # full strength over the oval, fading over its edge (strongest only in the middle, the bag
    # and the crease near the oval's edge hardly changed on a real face)
    wide = _soft(nodes.gray_image(region, bw, bh), _feather(parts, "under_eyes"))
    near = _soft(nodes.gray_image(region, bw, bh), _feather(parts, "eyes"))  # off the eye
    soft = bytes(map(min, wide, near))
    image.setAlphaChannel(nodes.gray_image(soft, bw, bh))
    painter = QPainter(out)
    painter.drawImage(x0, y0, image)
    painter.end()
    return out


def _tint_image(parts, mask, colour, soft=None, part=None):
    w, h = parts.rect[2], parts.rect[3]
    image = QImage(w, h, QImage.Format_ARGB32)
    image.fill(QColor(*colour))
    if soft is None:
        soft = _soft(mask, _feather(parts, part))
    image.setAlphaChannel(nodes.gray_image(soft, w, h))
    return image.convertToFormat(QImage.Format_ARGB32)


def _mouth(parts, near):
    """What is clearly not lip where the lips' soft edge reaches (`near`): the teeth and the dark
    inside of the mouth (face_parts.not_skin), worked out once per version of the masks."""
    key = ("mouth", parts.version)
    if key not in parts.extra:
        region = bytes(255 if v else 0 for v in near)
        parts.extra[key] = fp.not_skin(nodes.bgra_bytes(parts.original), region,
                                       parts.lips_rgb or parts.skin_rgb or (128, 128, 128))
    return parts.extra[key]


def _apply_tint(parts, children, part, names, source_rgb, target, strength):
    """A colour (Color mode keeps the texture) and its lightness over `part`, at `strength`."""
    colour, light = children[names[0]], children[names[1]]
    x, y, w, h = parts.rect
    soft = _faded_skin(parts) if part == "skin" else _soft(parts.masks[part],
                                                            _feather(parts, part))
    if part == "lips":  # the soft edge never reaches the teeth nor the dark of the mouth
        soft = bytes(min(a, 255 - t) for a, t in zip(soft, _mouth(parts, soft)))
    colour.setPixelData(QByteArray(nodes.bgra_bytes(_tint_image(parts, parts.masks[part], target,
                                                                soft, part))), x, y, w, h)
    colour.setOpacity(round(255 * strength / 100))
    gamma = fp.tone_gamma(source_rgb, target) ** (strength / 100)
    light.setFilter(nodes.configured_filter("levels", {"gammavalue": round(gamma, 3)}))
    colour.setVisible(True)
    light.setVisible(True)
    return list(names)


def _apply_tone(parts, children, tone, realistic):
    for name in (TONE_COLOUR, TONE_LIGHT, TONE_REAL):
        children[name].setVisible(False)
    if not tone or not tone[2] or parts.skin_rgb is None:
        return []
    if realistic is not None:
        real = children[TONE_REAL]
        x, y, w, h = parts.rect
        real.setPixelData(QByteArray(nodes.bgra_bytes(realistic)), x, y, w, h)
        real.setOpacity(round(255 * tone[2] / 100))
        real.setVisible(True)
        return [TONE_REAL]
    index, undertone, strength = tone
    return _apply_tint(parts, children, "skin", (TONE_COLOUR, TONE_LIGHT), parts.skin_rgb,
                       fp.tone_target(index, undertone), strength)


def _apply_lips(parts, children, lips):
    for name in (LIPS_COLOUR, LIPS_LIGHT):
        children[name].setVisible(False)
    if not lips or not lips[1] or parts.lips_rgb is None:
        return []
    key, strength = lips
    return _apply_tint(parts, children, "lips", (LIPS_COLOUR, LIPS_LIGHT), parts.lips_rgb,
                       fp.lip_colour(key), strength)


def _apply_eyes(parts, children, eyes):
    tint = children[EYES_COLOUR]
    tint.setVisible(False)
    if not eyes or not eyes[1]:
        return []
    key, strength = eyes
    x, y, w, h = parts.rect
    tint.setPixelData(QByteArray(nodes.bgra_bytes(_tint_image(parts, _iris(parts),
                                                              fp.eye_colour(key), part="eyes"))),
                      x, y, w, h)
    tint.setOpacity(round(255 * strength / 100))
    tint.setVisible(True)
    return [EYES_COLOUR]


def apply(doc, parts, values, tone=None, realistic=None, lips=None, eyes=None):
    """Show `values` ({part: {control: value}}), the skin `tone` ((Monk 1..10, undertone,
    strength 0..100), with `realistic` the image `realistic_image` made for it) and the lip
    colour `lips` and the eye colour `eyes` ((key, strength)) as the preview; returns the names
    of the layers that change something. A preview built for other masks is built again."""
    group = find_group(doc, parts.face.number)
    children = {child.name(): child for child in group.childNodes()} if group else {}
    if set(children) != _expected(parts) or _built_for(doc, parts) != parts.version:
        if group is not None:
            group.remove()
        group = _build(doc, parts)
        _BUILT[(id(doc), parts.face.number)] = parts.version
        children = {child.name(): child for child in group.childNodes()}
    group.setVisible(True)
    side = min(parts.face.box[2], parts.face.box[3])
    shown = []
    _krita.breathe()
    if "skin" in parts.masks:
        shown += _apply_tone(parts, children, tone, realistic)
        _krita.breathe()
    if "lips" in parts.masks:
        shown += _apply_lips(parts, children, lips)
    if "eyes" in parts.masks:
        shown += _apply_eyes(parts, children, eyes)
    for part in fp.PARTS:
        if part not in parts.masks:
            continue
        for layer in fp.layers(part, values.get(part, {}), side):
            node = children[layer_name(part, layer.control)]
            if layer.filter is not None:
                node.setFilter(nodes.configured_filter(layer.filter, layer.properties))
            node.setOpacity(layer.opacity)
            node.setVisible(layer.shown)
            if layer.shown:
                shown.append(node.name())
    # Krita does not redraw a filter layer whose filter changed: without this refresh the
    # sliders showed nothing on screen (reported). It takes up to 3.6 s on a 4225 px photo, below
    # the desktop's "not responding" (the preview is built hidden, so it is the only long step)
    _krita.breathe()
    doc.refreshProjection()
    return shown


_BUILT = {}  # (document, face) -> the masks' version the preview was built for


def _built_for(doc, parts):
    return _BUILT.get((id(doc), parts.face.number), parts.version)


def compare(doc, number, original):
    """Show the photo without the preview (`original`) or with it; False without a preview."""
    group = find_group(doc, number)
    if group is None:
        return False
    group.setVisible(not original)
    doc.refreshProjection()
    return True


def commit(doc, parts):
    """Bake the preview into one "Retouched face" layer (the retouched pixels over every mask,
    with a soft edge) and remove the masks and the preview. Returns the layer, or None when there
    was no preview."""
    group = find_group(doc, parts.face.number)
    if group is None:
        return None
    masks = _masks_group(doc, parts.face.number)
    if masks is not None:
        masks.setVisible(False)
    group.setVisible(True)
    x, y, w, h = parts.rect
    _krita.breathe()
    with preview.hidden(doc):
        doc.refreshProjection()
        doc.waitForDone()
        image = doc.projection(x, y, w, h).convertToFormat(QImage.Format_ARGB32)
    _krita.breathe()
    everything = _soft(_union(list(parts.masks.values()), w, h), _feather(parts, "skin"))
    if "skin" in parts.masks:  # the skin's edge reaches past its mask (skin by colour)
        everything = bytes(map(max, everything, _faded_skin(parts)))
    image.setAlphaChannel(nodes.gray_image(everything, w, h))
    _krita.breathe()
    group.remove()
    if masks is not None:
        masks.remove()
    _BUILT.pop((id(doc), parts.face.number), None)
    layer = nodes.new_paint_layer(doc, RETOUCHED)
    doc.rootNode().addChildNode(layer, None)
    layer.setPixelData(QByteArray(nodes.bgra_bytes(image.convertToFormat(QImage.Format_ARGB32))),
                       x, y, w, h)
    doc.refreshProjection()
    return layer


def discard(doc, number):
    """Take out the face's preview and masks; False when there was neither."""
    removed = False
    for node in (find_group(doc, number), _masks_group(doc, number)):
        if node is not None:
            node.remove()
            removed = True
    _BUILT.pop((id(doc), number), None)
    if removed:
        doc.refreshProjection()
    return removed


remove = discard  # the name the panel used before Apply and Discard


# -- realistic skin tone ----------------------------------------------------------------------

def _pixels(bgra, mask, threshold, step=REAL_SAMPLE):
    """(r, g, b) of every `step`-th pixel whose mask is at least `threshold`."""
    return [(bgra[4 * i + 2], bgra[4 * i + 1], bgra[4 * i]) for i in range(0, len(mask), step)
            if mask[i] >= threshold]


def realistic_gains(doc, parts, tone, undertone="neutral", seed=None, engine=None, settings=None):
    """The colour gains of Monk `tone`, realistic: FLUX.2 Klein paints the person with the tone
    and its skin's colours (darkest to lightest) are matched to the photo's skin (Klein also
    turns the face and changes the features, so only its colours are taken)."""
    from ..prompting import klein_text
    from . import jobs, klein_edit
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    x, y, w, h = parts.rect
    region = parts.original
    size = plan.klein_size(w, h)
    with _krita.scratch() as folder:
        names = [_krita.upload(engine, _krita.scaled(region, *size), folder, "portrait", "image")]
    instruction = klein_text.skin_tone_instruction(fp.tone_words(tone, undertone))
    painted = klein_edit._run(engine, settings, seed, 4, instruction, size, names, (w, h), None)
    mask = parts.masks["skin"]
    inner = nodes.gray_bytes(nodes.blurred(mask, REAL_INNER))
    theirs = sorted(_pixels(nodes.bgra_bytes(painted), inner, 250),
                    key=lambda p: 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2])
    dark, light = (round(share * len(theirs)) for share in REAL_TRIM)
    theirs = theirs[dark:len(theirs) - light]
    ours = _pixels(nodes.bgra_bytes(region), nodes.gray_bytes(mask), 200)
    return fp.transfer_gains(fp.tone_bands(ours), fp.tone_bands(theirs))


def realistic_image(parts, gains):
    """The photo's skin with the gains of `realistic_gains`, its alpha the skin faded in from
    its edge: what the "Skin tone (realistic)" layer holds (made again when the mask changes)."""
    w, h = parts.rect[2], parts.rect[3]
    faded = _faded_skin(parts)
    toned = fp.transfer(nodes.bgra_bytes(parts.original), faded.translate(
        bytes([0] + [255] * 255)), gains)  # every pixel the faded edge reaches
    image = QImage(toned, w, h, w * 4, QImage.Format_ARGB32).copy()
    image.setAlphaChannel(nodes.gray_image(faded, w, h))
    return image.convertToFormat(QImage.Format_ARGB32)


def realistic_tone(doc, parts, tone, undertone="neutral", seed=None, engine=None, settings=None):
    """realistic_gains then realistic_image, in one call."""
    return realistic_image(parts, realistic_gains(doc, parts, tone, undertone, seed, engine,
                                                  settings))
