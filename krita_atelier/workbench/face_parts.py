"""Portrait: which faces are big enough to retouch part by part, where each part may be in a
face, and the Krita filter each control becomes (pure Python).

Checked on a real photo (faces of 416 and 505 px): SAM 3.1 finds eyes, eyebrows, nose, lips and
face skin precisely on an enlarged crop of the face, plus the odd thing of the right shape in the
wrong place (a pink straw below the mouth as "lips"), which the zones leave out.
"""
import math
from dataclasses import dataclass

MIN_FACE_SIDE = 180  # px on the face's short side: in a 420 px face the eyes are ~18 px tall,
# in a smaller one than this they are too few pixels to retouch on their own

PARTS = ("heal", "under_eyes", "skin", "nose", "lips", "teeth", "eyebrows", "eyes")  # stacked in
# this order (bottom first); SAM does not look for the teeth (the light, colourless pixels of the
# mouth), the spots to heal (painted by the user) nor what is under the eyes (below each eye)
SAM_PARTS = ("skin", "nose", "lips", "eyebrows", "eyes")
# What SAM is asked for each part (its detections joined): on a closed mouth "lips" found only the
# upper lip, "lower lip" found the other one.
CONCEPTS = {"skin": ("face skin",), "nose": ("nose",), "lips": ("lips", "lower lip"),
            "eyebrows": ("eyebrow",), "eyes": ("eye",)}
# Where the centre of each part may be, as a share of the face's box (x, y).
ZONES = {"skin": ((-0.1, 1.1), (-0.1, 1.1)), "heal": ((-0.1, 1.1), (-0.1, 1.1)),
         "under_eyes": ((0.0, 1.0), (0.25, 0.7)), "nose": ((0.15, 0.85), (0.25, 0.8)),
         "lips": ((0.1, 0.9), (0.55, 0.97)), "teeth": ((0.1, 0.9), (0.55, 0.97)),
         "eyebrows": ((0.0, 1.0), (0.05, 0.5)),
         "eyes": ((0.0, 1.0), (0.15, 0.6))}

_CONTROLS = {"heal": (), "under_eyes": ("reduce",),
             "skin": ("smoothing", "warmth", "brightness"), "nose": ("brightness",),
             "lips": ("colour", "saturation", "brightness", "sharpness"),
             "teeth": ("whiteness", "brightness"),
             "eyebrows": ("darkness", "sharpness"),
             "eyes": ("brightness", "sharpness", "saturation")}
RANGES = {"brightness": (-100, 100), "sharpness": (0, 100), "saturation": (-100, 100),
          "darkness": (0, 100), "colour": (-100, 100), "warmth": (-100, 100),
          "smoothing": (0, 100), "whiteness": (0, 100), "reduce": (0, 100)}

BRIGHTNESS_GAMMA = 0.6  # a face part takes less than a whole photo: gamma 2^0.6 at 100
SHARPEN_AMOUNT = 3.0  # unsharp amount at sharpness 100 (1.5 on a 2 px radius hardly showed)
SHARPEN_RADIUS = 120  # unsharp half size = face side / this
DARKEN = 0.45  # gamma taken away at darkness 100
SATURATION = 0.6  # HSV saturation steps per step
HUE = 0.3  # HSV hue steps per colour step (30 at 100: lips redder or more purple, still lips)
WARMTH = 0.15  # colour balance steps per warmth step (0.3 made a face orange at 30)
SMOOTH_RADIUS = 80  # blur radius = face side / this
WHITEN_SATURATION = 0.8  # HSV saturation taken from the teeth per whiteness step
WHITEN_VALUE = 0.15  # and HSV value given
DARK_KEEP = 0.35  # under the eyes, a detail darker than its surroundings (a crease, the line of
# a bag) keeps this share of its depth: thinner than the blur, the lift alone left it whole
MAX_REDUCE = 0.9  # the lifted layer's opacity at reduce 100: a trace of the shape stays
UNDER_EYE = (0.3, 0.7, 1.6, 2.2)  # the oval under an eye, as shares of the eye's box: left
# margin, top (from the eye's top), width, height
MAX_SMOOTHING = 0.7  # the blurred skin's opacity at smoothing 100: some texture always stays


@dataclass(frozen=True)
class Face:
    number: int  # 1 = the leftmost
    box: tuple  # x, y, width, height in document pixels
    eligible: bool


@dataclass(frozen=True)
class PartLayer:
    control: str
    filter: str
    properties: dict
    opacity: int  # 0..255
    shown: bool  # False: the control is at zero, the layer changes nothing


def eligible(box):
    return min(box[2], box[3]) >= MIN_FACE_SIDE


def faces(boxes):
    """The faces found, left to right, each marked eligible or too small."""
    ordered = sorted((tuple(box) for box in boxes), key=lambda b: (b[0], b[1]))
    return [Face(number, box, eligible(box)) for number, box in enumerate(ordered, 1)]


def in_zone(part, part_box, face_box):
    """Whether a part found by SAM stands where that part of this face can be."""
    if part not in ZONES:
        raise ValueError(f"unknown face part {part!r}; expected one of {PARTS}")
    (x0, x1), (y0, y1) = ZONES[part]
    fx, fy, fw, fh = face_box
    px, py, pw, ph = part_box
    rx = (px + pw / 2 - fx) / fw
    ry = (py + ph / 2 - fy) / fh
    return x0 <= rx <= x1 and y0 <= ry <= y1


def controls(part):
    return _CONTROLS[part]


def _check(part, values):
    for control, value in values.items():
        if control not in _CONTROLS[part]:
            raise ValueError(f"{part} has no control {control!r}; it has {_CONTROLS[part]}")
        low, high = RANGES[control]
        if not low <= value <= high:
            raise ValueError(f"{control} must be within {low}..{high}, got {value}")


def _filter(control, value, face_side):
    if control == "brightness":
        return "levels", {"gammavalue": round(2 ** (BRIGHTNESS_GAMMA * value / 100), 3)}, 255
    if control == "darkness":
        return "levels", {"gammavalue": round(1 - DARKEN * value / 100, 3)}, 255
    if control == "sharpness":
        return "unsharp", {"halfSize": max(1, round(face_side / SHARPEN_RADIUS)),
                           "amount": round(SHARPEN_AMOUNT * value / 100, 3), "threshold": 0,
                           "lightnessOnly": True}, 255
    if control == "saturation":
        return "hsvadjustment", {"h": 0, "s": round(SATURATION * value), "v": 0}, 255
    if control == "colour":
        return "hsvadjustment", {"h": round(HUE * value), "s": 0, "v": 0}, 255
    if control == "warmth":
        shift = round(WARMTH * value)
        return "colorbalance", {"cyan_red_midtones": shift, "magenta_blue_midtones": -shift,
                                "preserve_luminosity": True}, 255
    if control == "whiteness":  # less yellow, a little lighter
        return "hsvadjustment", {"h": 0, "s": -round(WHITEN_SATURATION * value),
                                 "v": round(WHITEN_VALUE * value)}, 255
    if control == "reduce":  # a painted layer (lift), not a filter: its opacity
        return None, {}, round(255 * MAX_REDUCE * value / 100)
    if control == "smoothing":
        radius = max(1, round(face_side / SMOOTH_RADIUS))
        return ("gaussian blur", {"horizRadius": radius, "vertRadius": radius, "lockAspect": True},
                round(255 * MAX_SMOOTHING * value / 100))
    raise ValueError(f"unknown control {control!r}")


def layers(part, values, face_side):
    """One PartLayer per control of `part` (all of them, a control at zero not shown), for a face
    of `face_side` px; `values` holds the controls that are not zero."""
    _check(part, values)
    out = []
    for control in _CONTROLS[part]:
        value = values.get(control, 0)
        name, properties, opacity = _filter(control, value, face_side)
        out.append(PartLayer(control, name, properties, opacity if value else 255, bool(value)))
    return out


# The Monk Skin Tone scale (Dr. Ellis Monk; skintone.google): ten tones from the lightest to the
# darkest, named by tone in the panel and never by ethnicity (any group spans many tones).
MONK = ((0xF6, 0xED, 0xE4), (0xF3, 0xE7, 0xDB), (0xF7, 0xEA, 0xD0), (0xEA, 0xDA, 0xBA),
        (0xD7, 0xBD, 0x96), (0xA0, 0x7E, 0x56), (0x82, 0x5C, 0x43), (0x60, 0x41, 0x34),
        (0x3A, 0x31, 0x2A), (0x29, 0x24, 0x20))
UNDERTONES = {"warm": (1.05, 1.0, 0.9), "neutral": (1.0, 1.0, 1.0), "cool": (0.97, 0.98, 1.06)}
TONE_GAMMA_RANGE = (0.4, 2.5)  # how far the lightness may move: a big jump looks painted on


def luminance(rgb):
    r, g, b = rgb
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255


def tone_target(tone, undertone="neutral"):
    """The colour of Monk tone `tone` (1..10) with a warm, neutral or cool undertone."""
    if not 1 <= tone <= len(MONK):
        raise ValueError(f"tone must be 1..{len(MONK)}, got {tone}")
    if undertone not in UNDERTONES:
        raise ValueError(f"undertone must be one of {tuple(UNDERTONES)}, got {undertone!r}")
    return tuple(min(255, round(v * k)) for v, k in zip(MONK[tone - 1], UNDERTONES[undertone]))


def mean_colour(bgra, mask):
    """Mean (r, g, b) of the BGRA pixels where the mask (one byte each) is >= 128; None if none."""
    count = total_r = total_g = total_b = 0
    for i, m in enumerate(mask):
        if m >= 128:
            total_b += bgra[4 * i]
            total_g += bgra[4 * i + 1]
            total_r += bgra[4 * i + 2]
            count += 1
    if not count:
        return None
    return (round(total_r / count), round(total_g / count), round(total_b / count))


def tone_gamma(current, target):
    """Levels gamma that brings the skin's mean lightness to the tone's (in ** (1 / gamma))."""
    low, high = TONE_GAMMA_RANGE
    cur = min(0.99, max(0.01, luminance(current)))
    want = min(0.99, max(0.01, luminance(target)))
    if abs(cur - want) < 1e-6:
        return 1.0
    return round(min(high, max(low, math.log(cur) / math.log(want))), 3)


# Skin tone reaches the person's neck, ears and chest: SAM's "skin" is looked for in a region
# around the face (checked: on the couple photo it found her face, neck and chest as one
# detection, and once merged it with the neighbour's arm into a detection twice as wide).
TONE_REGION = (0.5, 0.2, 2.0, 2.2)  # left and up of the face, width and height, in face sizes
TONE_COVER = 0.5  # share of the face's box a detection must cover to be this person's skin
TONE_MAX_WIDTH = 1.6  # times the face's width: wider, it holds someone else too


def tone_region(face_box, width, height):
    """The region around a face where its person's skin is looked for, inside the picture."""
    x, y, w, h = face_box
    left, up, wide, tall = TONE_REGION
    rx, ry = max(0, round(x - left * w)), max(0, round(y - up * h))
    return (rx, ry, min(width - rx, round(wide * w)), min(height - ry, round(tall * h)))


def pick_skin(boxes, coverage, face_box):
    """Index of the detection that is this person's skin: the largest covering the face and not
    much wider than it; None when none covers the face."""
    fw = face_box[2]
    fitting = [i for i, (box, share) in enumerate(zip(boxes, coverage))
               if share >= TONE_COVER and box[2] <= TONE_MAX_WIDTH * fw]
    return max(fitting, key=lambda i: boxes[i][2] * boxes[i][3], default=None)


WHITE_ABOVE = 0.08  # lighter than the skin by this much and ...
WHITE_SATURATION = 0.22  # ... this colourless: the white of an eye, a tooth
DARK_SHARE = 0.5  # darker than half the skin's lightness: a pupil, the lashes


def _classify(bgra, region, skin_rgb, dark):
    if len(bgra) != 4 * len(region):
        raise ValueError("bgra must hold four bytes per region byte")
    skin = luminance(skin_rgb)
    out = bytearray(len(region))
    for i, inside in enumerate(region):
        if inside < 128:
            continue
        b, g, r = bgra[4 * i], bgra[4 * i + 1], bgra[4 * i + 2]
        light = luminance((r, g, b))
        high = max(r, g, b)
        saturation = (high - min(r, g, b)) / high if high else 0
        if (light > skin + WHITE_ABOVE and saturation < WHITE_SATURATION) or \
                (dark and light < DARK_SHARE * skin):
            out[i] = 255
    return bytes(out)


def not_skin(bgra, region, skin_rgb):
    """255 where a pixel inside `region` (the eyes and the mouth, one byte each) is clearly not
    skin and keeps its colour under a new skin tone: light and colourless (whites of the eyes,
    teeth) or very dark (pupils, lashes). Everything else there (eyelids, lips) takes the tone:
    leaving them out by shape left light rings around the eyes and the lips."""
    return _classify(bgra, region, skin_rgb, dark=True)


IRIS_DARK = 0.6  # the iris and the pupil are darker than this share of the skin's lightness


def iris(bgra, region, skin_rgb):
    """255 where a pixel inside the eye's mask is the iris or the pupil: darker than the skin.
    SAM's eye holds part of the lids and the white, which a shadow can leave greyish rather than
    white: an eye colour over the whole mask painted the lids (checked on a real photo)."""
    if len(bgra) != 4 * len(region):
        raise ValueError("bgra must hold four bytes per region byte")
    limit = IRIS_DARK * luminance(skin_rgb)
    out = bytearray(len(region))
    for i, inside in enumerate(region):
        if inside >= 128 and luminance((bgra[4 * i + 2], bgra[4 * i + 1], bgra[4 * i])) < limit:
            out[i] = 255
    return bytes(out)


def whites(bgra, region, skin_rgb):
    """255 where a pixel inside `region` is light and colourless: the teeth in the mouth, the
    white of an eye; not the dark inside of the mouth nor a pupil."""
    return _classify(bgra, region, skin_rgb, dark=False)


# Realistic skin tone: FLUX.2 Klein paints the person with the tone (realistic shading, but it
# also turns the face and changes the features: checked), so only its colours are taken. The
# original skin's pixels, sorted by lightness, take the colour of Klein's skin at the same place
# of its own scale; each pixel keeps its place and texture.
TONE_BINS = 12
# Words for Klein's instruction (never shown in the panel, which names tones by their number).
_TONE_WORDS = ("very light, fair", "very light, fair", "light", "light", "medium light",
               "medium brown", "brown", "deep dark brown", "very deep dark brown",
               "very deep dark brown")


def tone_words(tone, undertone="neutral"):
    if not 1 <= tone <= len(_TONE_WORDS):
        raise ValueError(f"tone must be 1..{len(_TONE_WORDS)}, got {tone}")
    if undertone not in UNDERTONES:
        raise ValueError(f"undertone must be one of {tuple(UNDERTONES)}, got {undertone!r}")
    return f"{_TONE_WORDS[tone - 1]} (Monk skin tone {tone}) with {undertone} undertones"


def tone_bands(pixels, bins=TONE_BINS):
    """[(lightness 0..255, r, g, b)] mean of each share of the pixels, darkest first."""
    ordered = sorted((0.2126 * r + 0.7152 * g + 0.0722 * b, r, g, b) for r, g, b in pixels)
    n = len(ordered)
    if n < bins:
        raise ValueError(f"tone bands need at least {bins} pixels, got {n}")
    bands = []
    for i in range(bins):
        chunk = ordered[i * n // bins:(i + 1) * n // bins]
        bands.append(tuple(sum(p[k] for p in chunk) / len(chunk) for k in range(4)))
    return bands


def transfer_gains(src, dst):
    """Per lightness 0..255, the (r, g, b) gains that take the source band there to the matching
    destination band (interpolated between bands, the ends held)."""
    ratios = [tuple(d[k] / max(1.0, s[k]) for k in (1, 2, 3)) for s, d in zip(src, dst)]
    lights = [s[0] for s in src]
    gains = []
    for value in range(256):
        if value <= lights[0]:
            gains.append(ratios[0])
            continue
        if value >= lights[-1]:
            gains.append(ratios[-1])
            continue
        i = max(j for j in range(len(lights)) if lights[j] <= value)
        span = lights[i + 1] - lights[i]
        f = (value - lights[i]) / span if span else 0.0
        gains.append(tuple(a + (b - a) * f for a, b in zip(ratios[i], ratios[i + 1])))
    return gains


def transfer(bgra, mask, gains):
    """BGRA bytes with each masked pixel's colour multiplied by the gains of its lightness,
    blended by the mask (one byte per pixel)."""
    out = bytearray(bgra)
    for i, m in enumerate(mask):
        if not m:
            continue
        j = 4 * i
        b, g, r = bgra[j], bgra[j + 1], bgra[j + 2]
        gr, gg, gb = gains[min(255, int(0.2126 * r + 0.7152 * g + 0.0722 * b + 0.5))]
        k = m / 255
        out[j + 2] = round(r + (min(255.0, r * gr) - r) * k)
        out[j + 1] = round(g + (min(255.0, g * gg) - g) * k)
        out[j] = round(b + (min(255.0, b * gb) - b) * k)
    return bytes(out)


# The mask layers the user sees and retouches, one colour each (shown at half opacity).
MASK_COLOURS = {"eyes": (0, 200, 255), "eyebrows": (40, 200, 80), "nose": (240, 200, 0),
                "lips": (255, 60, 150), "teeth": (160, 80, 255), "skin": (255, 140, 0),
                "heal": (255, 255, 255), "under_eyes": (40, 60, 255)}

# Eye colours: a Color-mode tint over the iris (the eye without its white).
EYE_COLOURS = (("brown", (110, 70, 40)), ("hazel", (140, 110, 60)), ("green", (70, 130, 70)),
               ("blue", (60, 120, 190)), ("grey", (125, 135, 145)), ("amber", (190, 130, 45)))


def eye_colour(key):
    colours = dict(EYE_COLOURS)
    if key not in colours:
        raise ValueError(f"eye colour must be one of {tuple(colours)}, got {key!r}")
    return colours[key]

# Lip colours: a Color-mode tint and a lightness, like the skin tone.
LIP_COLOURS = (("nude", (196, 140, 120)), ("pink", (220, 110, 140)), ("coral", (240, 112, 90)),
               ("red", (175, 30, 45)), ("berry", (125, 30, 70)), ("brown", (120, 70, 55)))


def lip_colour(key):
    colours = dict(LIP_COLOURS)
    if key not in colours:
        raise ValueError(f"lip colour must be one of {tuple(colours)}, got {key!r}")
    return colours[key]


# Final touch: the eyes a little brighter and in focus, the lips and the eyebrows in focus; a
# starting point the sliders show, tuned on a real face (more looked retouched).
FINAL_TOUCH = {"eyes": {"brightness": 20, "sharpness": 50}, "lips": {"sharpness": 35},
               "eyebrows": {"sharpness": 40}}


def final_touch(values, found):
    """`values` ({part: {control: value}}) with the final touch set on the parts `found`; the
    other controls kept."""
    out = {part: dict(controls) for part, controls in values.items()}
    for part, controls in FINAL_TOUCH.items():
        if part in found:
            out.setdefault(part, {}).update(controls)
    return out


def lift(bgra, low, ref, mask):
    """Dark circles and bags out, the skin's detail kept: under `mask` each pixel trades its own
    shading (`low`, the photo blurred) for the cheek's (`ref`, the blurred photo just below), so
    the darkness, the bluish cast and the bag's shadow go and the pores stay; where the cheek is
    the darker side the shading stays (never darker). A detail darker than its surroundings (a
    crease, the line under a bag) keeps only DARK_KEEP of its depth."""
    out = bytearray(bgra)
    lum = lambda v: 0.0722 * v[0] + 0.7152 * v[1] + 0.2126 * v[2]  # noqa: E731 - b, g, r
    for i, m in enumerate(mask):
        if m:
            k = 4 * i
            shift = [ref[k + c] - low[k + c] for c in range(3)]
            if lum(shift) <= 0:
                shift = [0, 0, 0]  # a lifted shadow, not a moved one
            detail = [bgra[k + c] - low[k + c] for c in range(3)]
            soften = [(1 - DARK_KEEP) * -d for d in detail] if lum(detail) < 0 else [0, 0, 0]
            for c in range(3):
                out[k + c] = max(0, min(255, round(bgra[k + c] + shift[c] + soften[c])))
    return bytes(out)


MATTE = (0.25, 0.75)  # along skin -> hair, a pixel this near the skin is skin, this far is hair
MATTE_MIN = 400  # squared RGB distance below which both sides look alike: the base is kept


def edge_matte(bgra, inside, outside, base, band):
    """How much each pixel of `band` belongs to the part, by its colour between the part's
    colour around it (`inside`) and the surroundings' (`outside`); `base` elsewhere and where
    both look alike. Four bytes a pixel in the images, one in `base` and `band`."""
    low, high = MATTE
    out = bytearray(base)
    for i, b in enumerate(band):
        if not b:
            continue
        k = 4 * i
        sb, sg, sr = inside[k], inside[k + 1], inside[k + 2]
        db, dg, dr = outside[k] - sb, outside[k + 1] - sg, outside[k + 2] - sr
        length = db * db + dg * dg + dr * dr
        if length < MATTE_MIN:
            continue
        t = ((bgra[k] - sb) * db + (bgra[k + 1] - sg) * dg + (bgra[k + 2] - sr) * dr) / length
        out[i] = max(0, min(255, round(255 * (high - t) / (high - low))))
    return bytes(out)


def under_eye_boxes(eye_boxes):
    """The oval below each eye where dark circles are, (x, y, w, h) in the eyes' pixels."""
    left, top, width, height = UNDER_EYE
    return [(x - left * w, y + top * h, width * w, height * h) for x, y, w, h in eye_boxes]


def union_rect(a, b):
    """The smallest (x, y, w, h) holding both rects."""
    x0, y0 = min(a[0], b[0]), min(a[1], b[1])
    x1, y1 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
    return (x0, y0, x1 - x0, y1 - y0)

# A face parser's classes (CelebAMask-HQ, comfyui_nodes/atelier_faceparse) for Portrait's parts:
# each class of a part has its own boxes (an eye, an eyebrow), except where they make one part
# (the lips). The mouth (11, open lips) is left to Portrait's teeth heuristic.
PARSER_CLASSES = {"skin": ((1,),), "eyebrows": ((2,), (3,)), "eyes": ((4,), (5,)),
                  "nose": ((10,),), "lips": ((12, 13),)}


def _table(classes, on):
    return bytes(on if v in classes else 0 for v in range(256))


def _box(data, width, height, classes):
    """(x, y, w, h) around the pixels of `classes` in a class map, or None (rows read in C)."""
    hits = data.translate(_table(classes, 1))
    top = bottom = left = right = None
    for y in range(height):
        row = hits[y * width:(y + 1) * width]
        first = row.find(1)
        if first < 0:
            continue
        last = row.rfind(1)
        top = y if top is None else top
        bottom = y
        left = first if left is None else min(left, first)
        right = last if right is None else max(right, last)
    if top is None:
        return None
    return left, top, right - left + 1, bottom - top + 1


def parsed_parts(labels, width, height):
    """{part: (mask bytes 0/255, [boxes (x, y, w, h)])} of a face parser's class map (one byte
    per pixel), for the parts PARSER_CLASSES knows; a part the parser did not find is absent."""
    if len(labels) != width * height:
        raise ValueError(f"labels must be {width}x{height} bytes, got {len(labels)}")
    out = {}
    for part, groups in PARSER_CLASSES.items():
        wanted = {c for group in groups for c in group}
        mask = bytes(labels).translate(_table(wanted, 255))
        boxes = [box for box in (_box(labels, width, height, set(g)) for g in groups) if box]
        if boxes:
            out[part] = (mask, boxes)
    return out
