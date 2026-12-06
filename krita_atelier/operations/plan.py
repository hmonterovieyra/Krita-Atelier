"""Pure size, crop, placement and mask math for the Krita operations (no Krita or PyQt5)."""
from ..workbench.geometry import light_phrase

MAX_SIDE = 1536  # SDXL long-side limit on 6 GB VRAM; larger documents are generated smaller
CROP_SIDE = 1024  # crops are inpainted at this long side (small-region inpaint repaints surroundings)


def _round8(value, multiple=8):
    return max(multiple, int(round(value / multiple)) * multiple)


def _check_size(width, height):
    if width <= 0 or height <= 0:
        raise ValueError(f"size must be positive, got {width}x{height}")


def fit_long_side(width, height, target, multiple=8):
    """Scale (width, height) so the long side is `target`, both sides rounded to `multiple`."""
    _check_size(width, height)
    scale = target / max(width, height)
    return _round8(width * scale, multiple), _round8(height * scale, multiple)


def generation_size(width, height, max_side=MAX_SIDE, multiple=8):
    """Size to generate a document of width x height: multiples of 8, long side <= max_side."""
    _check_size(width, height)
    if max(width, height) > max_side:
        return fit_long_side(width, height, max_side, multiple)
    return _round8(width, multiple), _round8(height, multiple)


KLEIN_PIXELS = 1024 * 1024  # FLUX.2 Klein works at about one megapixel


def klein_size(width, height, pixels=KLEIN_PIXELS):
    """Size to edit a width x height picture with Klein: about `pixels`, the same shape,
    multiples of 16 (its latent)."""
    _check_size(width, height)
    scale = (pixels / (width * height)) ** 0.5
    return _round8(width * scale, 16), _round8(height * scale, 16)


def crop_box(bbox, canvas_width, canvas_height, margin_ratio=0.5, min_margin=32):
    """Crop (x, y, w, h) around bbox with a margin of max(min_margin, ratio * long side),
    clamped to the canvas, so the model sees enough context."""
    x, y, w, h = bbox
    if w <= 0 or h <= 0:
        raise ValueError(f"bbox must have a positive size, got {bbox!r}")
    margin = max(min_margin, int(round(margin_ratio * max(w, h))))
    left, top = max(0, x - margin), max(0, y - margin)
    right, bottom = min(canvas_width, x + w + margin), min(canvas_height, y + h + margin)
    return left, top, right - left, bottom - top


def _dilate_rows(rows, width, height, radius):
    """Each row's True cells spread `radius` cells left and right."""
    out = []
    for row in rows:
        spread = [False] * width
        for x, on in enumerate(row):
            if on:
                for nx in range(max(0, x - radius), min(width, x + radius + 1)):
                    spread[nx] = True
        out.append(spread)
    return out


def mask_outline(mask, width, height, thickness=2):
    """A band `thickness` pixels wide just outside a Grayscale8 mask (width * height bytes,
    >= 128 is marked), as 0/255 bytes: drawn around a mark so a vision model sees which thing
    is marked without the line covering it."""
    if len(mask) != width * height:
        raise ValueError(f"mask has {len(mask)} bytes, expected {width}x{height}")
    inside = [[mask[y * width + x] >= 128 for x in range(width)] for y in range(height)]
    grown = _dilate_rows(inside, width, height, thickness)
    columns = _dilate_rows([[grown[y][x] for y in range(height)] for x in range(width)],
                           height, width, thickness)
    return bytes(255 if columns[x][y] and not inside[y][x] else 0
                 for y in range(height) for x in range(width))


COLOUR_CONTRAST_LIMITS = (0.5, 2.0)  # how much colour matching may squeeze or stretch contrast


def _mean_std(values):
    mean = sum(values) / len(values)
    return mean, (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5


def colour_match_tables(object_pixels, ring_pixels, amount):
    """Three 256-byte lookup tables (R, G, B) moving the object's colour to its surroundings:
    each channel takes the ring's mean and spread (contrast change kept within
    COLOUR_CONTRAST_LIMITS), mixed with the original by `amount` (0..1)."""
    if not object_pixels or not ring_pixels:
        raise ValueError("colour matching needs pixels of the object and of its surroundings")
    if not 0 <= amount <= 1:
        raise ValueError(f"colour match amount must be 0..1, got {amount}")
    low, high = COLOUR_CONTRAST_LIMITS
    tables = []
    for channel in range(3):
        obj_mean, obj_std = _mean_std([p[channel] for p in object_pixels])
        ring_mean, ring_std = _mean_std([p[channel] for p in ring_pixels])
        ratio = min(high, max(low, ring_std / obj_std)) if obj_std > 0 else 1.0
        table = bytearray(256)
        for value in range(256):
            matched = ring_mean + (value - obj_mean) * ratio
            table[value] = min(255, max(0, int(round(value + amount * (matched - value)))))
        tables.append(bytes(table))
    return tables


TIGHT_BORDER_OPERATIONS =("replace", "modify", "add", "add_object", "details", "enhance_details",
                          "straighten")


def mask_softening(bbox, operation="remove"):
    """Grow and feather radii (px) for an inpaint mask made from a selection of this size.

    Remove grows the mask and feathers it outward, so the object's edge pixels and shadow go too;
    Integrate grows it twice as much, so the object can cast contact shadows on its surroundings.
    The other operations change what was selected: no growth and a small feather centred on the
    edge keep the change inside the selection without a hard seam."""
    side = max(bbox[2], bbox[3])
    if operation == "integrate":  # room around the object for its contact shadows and edges
        return max(8, int(round(0.08 * side))), max(4, int(round(0.04 * side)))
    if operation in TIGHT_BORDER_OPERATIONS:
        return 0, max(2, int(round(0.01 * side)))
    return max(4, int(round(0.04 * side))), max(3, int(round(0.03 * side)))


def placement_from_selection(x, y, width, height):
    """Feet at the bottom center of the selection, object as tall as the selection."""
    if width <= 0 or height <= 0:
        raise ValueError(f"selection must have a positive size, got {width}x{height}")
    return x + width // 2, y + height, height


def placement_from_bbox(x, y, width, height):
    """Feet at the bottom center of a painted mark box, object as tall as the box."""
    if width <= 0 or height <= 0:
        raise ValueError(f"mark box must have a positive size, got {width}x{height}")
    return x + width // 2, y + height, height


def paint_bbox(width, height, alpha):
    """(x, y, width, height) of the non-zero pixels of an alpha buffer (one byte per pixel),
    or None when nothing is painted. Unlike a layer's bounds this ignores transparent padding."""
    if width <= 0 or height <= 0 or len(alpha) < width * height:
        return None
    empty = b"\x00" * width
    top = next((y for y in range(height) if alpha[y * width:(y + 1) * width] != empty), None)
    if top is None:
        return None
    bottom = next(y for y in range(height - 1, top - 1, -1)
                  if alpha[y * width:(y + 1) * width] != empty)
    left, right = width, -1
    for y in range(top, bottom + 1):
        row = alpha[y * width:(y + 1) * width]
        first = len(row) - len(row.lstrip(b"\x00"))
        if first == width:
            continue
        left = min(left, first)
        right = max(right, width - (len(row) - len(row.rstrip(b"\x00"))) - 1)
    return left, top, right - left + 1, bottom - top + 1


# Klein's Add object keeps only what it added (operations.klein_edit._added).
ADD_CHANGE_SCALE = 4  # the change is blurred at this scale: a re-render shifts edges by a pixel
ADD_CHANGE_MIN = 30  # grey levels of blurred change: the object and its shadow (checked on a
# real street: the re-render of the rest stays below it, the robot and its shadow above)
ADD_CHANGE_LEVELS = bytes(255 if v > ADD_CHANGE_MIN else 0 for v in range(256))
ADD_GRID_SIDE = 256  # what is connected to the mark is found on a grid this size
ADD_EDGE_SCALE = 2  # room around the object, and its soft edge
ADD_EDGE_LEVELS = bytes([0] + [255] * 255)


def touching(mask, seeds, width, height):
    """255 where `mask` (bytes, 255 = on) is connected (4 neighbours) to a pixel that is on in
    both `mask` and `seeds`; meant for small grids (a few hundred pixels a side)."""
    size = width * height
    if len(mask) != size or len(seeds) != size:
        raise ValueError(f"mask and seeds must be {width}x{height} bytes")
    kept = bytearray(size)
    stack = [i for i in range(size) if mask[i] == 255 and seeds[i] == 255]
    for i in stack:
        kept[i] = 255
    while stack:
        i = stack.pop()
        x = i % width
        for j in ((i - 1) if x > 0 else -1, (i + 1) if x < width - 1 else -1,
                  i - width, i + width):
            if 0 <= j < size and not kept[j] and mask[j] == 255:
                kept[j] = 255
                stack.append(j)
    return bytes(kept)


def union_masks(width, height, masks):
    """Per-pixel maximum of document-sized 0/255 masks (empty list: an all-black mask)."""
    size = width * height
    for mask in masks:
        if len(mask) != size:
            raise ValueError(f"mask must be {width}x{height} bytes, got {len(mask)}")
    if not masks:
        return b"\x00" * size
    combined = bytes(masks[0])
    for mask in masks[1:]:
        combined = bytes(map(max, combined, mask))
    return combined


def intersect_masks(a, b):
    """Per-pixel minimum of two same-sized masks: what both hold, keeping their grades (a graded
    dark-areas mask limited to the user's selection)."""
    if len(a) != len(b):
        raise ValueError(f"masks differ in size: {len(a)} and {len(b)} bytes")
    return bytes(map(min, a, b))


def invert_mask(mask):
    """255 - value, so a white region becomes black (used to keep objects in colour)."""
    return bytes(255 - value for value in mask)


DEPTH_SPAN = 96  # grey levels of depth from the subject's to full blur (min-max depth map)


def depth_blur_area(depth, subject, sky=None, span=DEPTH_SPAN):
    """Depth of field's blur mask from a depth map (gray bytes, near is bright, min-max
    normalised): 0 at the subject's depth (the median under `subject`, gray bytes, >= 128 is the
    subject), rising to 255 at `span` levels nearer or farther. The subject itself stays 0. Where
    `sky` (gray bytes) is >= 128 the depth counts as 0, the farthest: DA3-Small has no sky head
    and put a clear sky nearer than a far city."""
    if len(subject) != len(depth) or (sky is not None and len(sky) != len(depth)):
        raise ValueError("depth, subject and sky masks must be the same size")
    if sky is not None:
        depth = bytes(0 if s >= 128 else d for d, s in zip(depth, sky))
    under = sorted(d for d, s in zip(depth, subject) if s >= 128)
    if not under:
        raise ValueError("depth of field needs a subject in the mask")
    centre = under[len(under) // 2]
    return bytes(0 if s >= 128 else min(255, abs(d - centre) * 255 // span)
                 for d, s in zip(depth, subject))


def noise_bytes(count, seed, amount):
    """`count` grey values spread evenly within `amount` of mid grey (128), the same for the same
    seed: the grain layer, built in one go."""
    import random
    table = bytes(128 - amount + (value * (2 * amount + 1)) // 256 for value in range(256))
    return random.Random(seed).randbytes(count).translate(table)


def radial_mask(width, height, inner=0.45, feather=0.25):
    """Vignette mask: 0 in the centre, 255 at the edges, ramping over `feather`.

    `inner` is the fraction of the half-diagonal that stays untouched and `feather` the width of
    the ramp; both are fractions of the half-diagonal, clamped to 0..1."""
    if width <= 0 or height <= 0:
        raise ValueError(f"mask must have a positive size, got {width}x{height}")
    if not 0.0 <= inner <= 1.0 or not 0.0 <= feather <= 1.0:
        raise ValueError(f"inner and feather must be 0..1, got {inner} and {feather}")
    cx, cy = (width - 1) / 2.0, (height - 1) / 2.0
    longest = (cx ** 2 + cy ** 2) ** 0.5 or 1.0
    start, end = inner, min(1.0, inner + feather)
    rows = []
    for y in range(height):
        row = bytearray(width)
        for x in range(width):
            d = (((x - cx) ** 2 + (y - cy) ** 2) ** 0.5) / longest
            if d <= start:
                row[x] = 0
            elif d >= end or end <= start:
                row[x] = 255
            else:
                row[x] = int(round(255 * (d - start) / (end - start)))
        rows.append(bytes(row))
    return b"".join(rows)


def object_prompt(prompt, light_from):
    """Prompt to generate an object alone, lit like the scene, on a neutral background SAM 3 cuts
    it out of (a green screen keyed green objects away)."""
    return (f"{prompt}, full body, isolated on a plain flat light grey background, studio photo, "
            f"light coming from {light_phrase(light_from)}, soft shadows on the subject")


MAX_SUBJECT_WORDS = 12  # SAM 3 reads a short phrase (its text encoder stops at 32 tokens)


def object_subject(prompt):
    """What SAM 3 looks for in the generated image: the description before the first comma
    (the rest is style and quality words), without a leading article."""
    words = (prompt or "").split(",")[0].split()
    if words and words[0].lower() in ("a", "an", "the"):
        words = words[1:]
    return " ".join(words[:MAX_SUBJECT_WORDS]) or "object"


def expand_canvas(width, height, left=0, top=0, right=0, bottom=0):
    """Arguments for Krita's doc.resizeImage(x, y, w, h) that grow the canvas on each side."""
    sides = (left, top, right, bottom)
    if any(s < 0 for s in sides):
        raise ValueError(f"expansion must not be negative, got {sides}")
    if not any(sides):
        raise ValueError("expand needs at least one side to grow")
    return -left, -top, width + left + right, height + top + bottom


def scale_expansion(width, height, left, top, right, bottom, max_side=MAX_SIDE):
    """Source size and paddings for the outpaint job, scaled down when the expanded canvas
    exceeds max_side (returns width, height, left, top, right, bottom)."""
    new_long = max(width + left + right, height + top + bottom)
    if new_long <= max_side:
        return width, height, left, top, right, bottom
    s = max_side / new_long
    pad = [_round8(p * s) if p else 0 for p in (left, top, right, bottom)]
    return (_round8(width * s), _round8(height * s), *pad)


def _ramp(distance, feather):
    """255 at the old edge fading to 0 `feather` px inside; distance 1 = first old pixel."""
    if distance > feather:
        return 0
    return int(255 * (feather - distance + 1) / (feather + 1))


def expand_mask(width, height, left=0, top=0, right=0, bottom=0, feather=32):
    """Grayscale mask (bytes, new_w * new_h) for the expanded canvas: 255 on the new area,
    0 on the old image, feathered `feather` px into the old image along expanded sides only."""
    new_w = width + left + right
    fx, fy = max(0, min(feather, width // 2)), max(0, min(feather, height // 2))
    xs = []
    for x in range(new_w):
        ox = x - left
        if ox < 0 or ox >= width:
            xs.append(255)
            continue
        d = min(ox + 1 if left else fx + 1, width - ox if right else fx + 1)
        xs.append(_ramp(d, fx))
    old_row = bytes(xs)
    new_row = b"\xff" * new_w
    rows = [new_row] * top
    for oy in range(height):
        d = min(oy + 1 if top else fy + 1, height - oy if bottom else fy + 1)
        vy = _ramp(d, fy)
        rows.append(old_row if vy == 0 else bytes(max(v, vy) for v in xs))
    rows.extend([new_row] * bottom)
    return b"".join(rows)


MODIFY_STRENGTH_RANGE = (0.2, 0.9)  # denoise of "modify": low keeps the shape, high changes more
DEFAULT_MODIFY_STRENGTH = 0.55


TECHNIQUE_STRENGTH_RANGE = (0.1, 0.95)
DEFAULT_TECHNIQUE_STRENGTH = 0.8  # real engine, Goya/Van Gogh/Flack: each painter's own look, same scene


def check_technique_strength(strength):
    """How strongly a technique repaints the canvas, inside TECHNIQUE_STRENGTH_RANGE."""
    low, high = TECHNIQUE_STRENGTH_RANGE
    value = round(float(strength), 2)
    if not low <= value <= high:
        raise ValueError(f"technique strength must be between {low} and {high}, got {strength}")
    return value


FIDELITY_RANGE = (0.0, 1.0)
DEFAULT_FIDELITY = 0.45  # with strength 0.8 on the real engine: the composition holds


STYLE_REFERENCE_RANGE = (0.0, 1.0)
DEFAULT_STYLE_REFERENCE = 0.0  # off: a generated example made every painter the same flat illustration


def check_style_reference(weight):
    """How much a technique's example image imposes its look (IP-Adapter); 0 or None: off."""
    if weight is None:
        return None
    low, high = STYLE_REFERENCE_RANGE
    value = round(float(weight), 2)
    if not low <= value <= high:
        raise ValueError(f"technique style reference must be between {low} and {high}, got {weight}")
    return value or None


def check_fidelity(fidelity):
    """How strictly a technique keeps the canvas edges (ControlNet strength); 0 or None: off."""
    if fidelity is None:
        return None
    low, high = FIDELITY_RANGE
    value = round(float(fidelity), 2)
    if not low <= value <= high:
        raise ValueError(f"technique fidelity must be between {low} and {high}, got {fidelity}")
    return value or None


PEOPLE_STRENGTH_RANGE = (0.0, 0.95)
# real engine, a couple at a bar with Frida Kahlo / Van Gogh / Hilma af Klint at 0.8: the people
# stay the same people at 0.4; at 0.5 the man already grows a beard. Off by default since the
# faces are kept by FACE_IDENTITY, which lets the bodies take the full technique.
DEFAULT_PEOPLE_STRENGTH = 0.0

FACE_IDENTITY_RANGE = (0.0, 1.0)
# real engine, the same couple at 0.8: 0.6 keeps both people (age, grey hair, glasses);
# 0.9 turns the faces into a photo; stopping the face guide early lets the faces drift again
DEFAULT_FACE_IDENTITY = 0.6
MAX_FACE_REFERENCES = 4  # one IP-Adapter per face: more would slow every step down


def check_face_identity(weight):
    """How strongly each real face guides the repaint (face IP-Adapter); 0 or None: off."""
    if weight is None:
        return None
    low, high = FACE_IDENTITY_RANGE
    value = round(float(weight), 2)
    if not low <= value <= high:
        raise ValueError(f"technique face identity must be between {low} and {high}, got {weight}")
    return value or None


def check_people_strength(strength):
    """How strongly a technique repaints the people in the canvas; 0 or None: like the rest."""
    if strength is None:
        return None
    low, high = PEOPLE_STRENGTH_RANGE
    value = round(float(strength), 2)
    if not low <= value <= high:
        raise ValueError(f"technique people strength must be between {low} and {high}, got {strength}")
    return value or None


def people_pass(strength, people_strength):
    """The lighter repaint for the people, or None when it would not be lighter than the rest."""
    if people_strength is None or people_strength >= strength:
        return None
    return people_strength


def canvas_is_blank(rgba):
    """True when the pixels (4 bytes each, any channel order) are all one colour, or there are
    none: there is nothing on the canvas for a technique to repaint."""
    first = rgba[:4]
    return all(rgba[i:i + 4] == first for i in range(4, len(rgba), 4))


def check_strength(strength):
    """The modify strength as a float inside MODIFY_STRENGTH_RANGE; ValueError otherwise."""
    low, high = MODIFY_STRENGTH_RANGE
    value = round(float(strength), 2)
    if not low <= value <= high:
        raise ValueError(f"modify strength must be between {low} and {high}, got {strength}")
    return value


def technique_shares(weights):
    """Each technique's share of the mixed image in whole percent (adding up to 100), the same
    proportions `layer_opacities` mixes the layers at."""
    layer_opacities(weights)  # the same validation as the mix itself
    values = [float(weight) for weight in weights]
    total = sum(values)
    exact = [100 * weight / total for weight in values]
    shares = [int(value) for value in exact]
    order = sorted(range(len(exact)), key=lambda i: (-(exact[i] - shares[i]), i))
    for i in order[:100 - sum(shares)]:
        shares[i] += 1
    return shares


def mark_brush_size(width, height):
    """Brush size (px) for marking an object: about 4 % of the short side, at least 8 px."""
    return max(8, int(round(0.04 * min(width, height))))


def layer_opacities(weights):
    """Per-layer opacity (0..1, bottom to top) so the stack mixes the images at `weights`.

    The bottom layer is fully opaque and every layer above is what is left of its own weight over
    the remaining one, which reproduces the requested proportions with normal blending."""
    if not weights:
        raise ValueError("at least one technique weight is needed")
    values = [float(weight) for weight in weights]
    if any(weight < 0 for weight in values) or sum(values) <= 0:
        raise ValueError(f"technique weights must be positive, got {weights}")
    total = sum(values)
    remaining = 1.0
    opacities = []
    for weight in reversed(values):
        share = weight / total
        opacities.append(round(share / remaining, 4) if remaining > 0 else 1.0)
        remaining -= share
    return list(reversed(opacities))


class DetailKind:
    """A body part the detail enhancer repaints: what SAM 3.1 looks for and the prompts."""

    def __init__(self, concept, positive, negative):
        self.concept, self.positive, self.negative = concept, positive, negative


# No photo words: the same prompts serve photographs and paintings (the model family decides).
DETAIL_KINDS = {
    "face": DetailKind("face", "detailed face, clear well-defined eyes, natural proportions, "
                               "coherent features, sharp focus",
                       "deformed face, asymmetric eyes, extra eyes, blurry, distorted mouth"),
    "hand": DetailKind("hand", "detailed hand, five fingers, natural relaxed pose, correct anatomy, "
                               "well-defined fingers",
                       "extra fingers, missing fingers, fused fingers, deformed hand, blurry"),
    "foot": DetailKind("foot", "detailed foot, five toes, correct anatomy, natural pose",
                       "extra toes, missing toes, deformed foot, blurry"),
}
DETAIL_STRENGTH_RANGE = (0.2, 0.7)  # above it the part stops looking like the original one
DEFAULT_DETAIL_STRENGTH = 0.4
MIN_DETAIL_SIDE = 24  # px: smaller detections are noise or too small to repaint usefully
MAX_DETAILS = 8  # per kind, so a crowd cannot queue dozens of jobs


def check_detail_strength(strength):
    low, high = DETAIL_STRENGTH_RANGE
    value = round(float(strength), 2)
    if not low <= value <= high:
        raise ValueError(f"detail strength must be between {low} and {high}, got {strength}")
    return value


def check_detail_kinds(kinds):
    """The chosen kinds in DETAIL_KINDS order, each once; ValueError for an unknown one."""
    unknown = [kind for kind in kinds if kind not in DETAIL_KINDS]
    if unknown:
        raise ValueError(f"unknown detail kind(s) {unknown}; expected some of {list(DETAIL_KINDS)}")
    return [kind for kind in DETAIL_KINDS if kind in kinds]


def worth_detailing(bbox):
    """True when a detection is big enough to repaint."""
    return min(bbox[2], bbox[3]) >= MIN_DETAIL_SIDE


def split_regions(width, height, alpha, cell=8, min_side=MIN_DETAIL_SIDE):
    """(x, y, width, height) of each separate painted area of a mask (one byte per pixel), in
    reading order. Areas closer than `cell` px are one region; areas smaller than `min_side`
    (stray specks of the brush) are dropped. Each region is enhanced on its own crop."""
    cols, rows = (width + cell - 1) // cell, (height + cell - 1) // cell
    painted = set()
    for y in range(height):
        line = alpha[y * width:(y + 1) * width]
        if not line.strip(b"\x00"):
            continue
        for x in range(width):
            if line[x] > 127:
                painted.add((x // cell, y // cell))
    regions, seen = [], set()
    for start in sorted(painted, key=lambda c: (c[1], c[0])):
        if start in seen:
            continue
        group, todo = [], [start]
        seen.add(start)
        while todo:
            cx, cy = todo.pop()
            group.append((cx, cy))
            for nx in (cx - 1, cx, cx + 1):
                for ny in (cy - 1, cy, cy + 1):
                    if (nx, ny) in painted and (nx, ny) not in seen and 0 <= nx < cols and 0 <= ny < rows:
                        seen.add((nx, ny))
                        todo.append((nx, ny))
        left = top = None
        right = bottom = -1
        for cx, cy in group:
            for y in range(cy * cell, min(height, (cy + 1) * cell)):
                for x in range(cx * cell, min(width, (cx + 1) * cell)):
                    if alpha[y * width + x] > 127:
                        left = x if left is None else min(left, x)
                        top = y if top is None else min(top, y)
                        right, bottom = max(right, x), max(bottom, y)
        box = (left, top, right - left + 1, bottom - top + 1)
        if min(box[2], box[3]) >= min_side:
            regions.append(box)
    return regions


INTEGRATE_COLOUR = 0.7  # Integrate: how far the object's colour moves to its surroundings
INTEGRATE_STRENGTH = 0.4  # Integrate with SDXL: repaint denoise (keeps the object, fixes its look)

# Integrate cuts out a pasted object that still sits on its own rectangle of background
CUTOUT_OPAQUE = 250  # alpha from which a pixel counts as opaque
CUTOUT_OPAQUE_SHARE = 0.98  # of the layer's box opaque: a pasted rectangle, not a cut-out shape
CUTOUT_MAX_SHARE = 0.9  # a layer covering this much of the picture is the photo, not a paste
CUTOUT_MATTE_SHARE = (0.03, 0.97)  # BiRefNet found an object, and not the whole rectangle
_OPAQUE = bytes(1 if v >= CUTOUT_OPAQUE else 0 for v in range(256))
_INSIDE = bytes(1 if v >= 128 else 0 for v in range(256))


def opaque_box(alpha, width, height):
    """(x, y, w, h) of what a layer holds (`alpha`, width * height bytes) when it is an opaque
    rectangle smaller than the picture: a pasted object still on its own background. None for
    an empty, see-through or already shaped layer, or one about as big as the picture."""
    rows = [y for y in range(height) if alpha[y * width:(y + 1) * width].count(0) != width]
    if not rows:
        return None
    top, bottom = rows[0], rows[-1] + 1
    left, right = width, 0
    for y in range(top, bottom):
        row = alpha[y * width:(y + 1) * width]
        if row.count(0) != width:
            left = min(left, width - len(row.lstrip(b"\0")))
            right = max(right, len(row.rstrip(b"\0")))
    w, h = right - left, bottom - top
    if w * h > CUTOUT_MAX_SHARE * width * height:
        return None
    opaque = sum(alpha[y * width + left:y * width + right].translate(_OPAQUE).count(1)
                 for y in range(top, bottom))
    return (left, top, w, h) if opaque >= CUTOUT_OPAQUE_SHARE * w * h else None


def matte_usable(matte):
    """True when BiRefNet's matte (gray bytes over the pasted box) holds an object that is not
    the whole box."""
    if not matte:
        return False
    low, high = CUTOUT_MATTE_SHARE
    return low <= bytes(matte).translate(_INSIDE).count(1) / len(matte) <= high


def cut_mark(mark, matte):
    """Integrate's mark limited to the cut-out object (both document-sized gray bytes)."""
    if len(mark) != len(matte):
        raise ValueError(f"mark and matte sizes differ: {len(mark)} != {len(matte)}")
    return bytes(map(min, mark, matte))
INTEGRATE_NEGATIVE = ("pasted, cutout, sticker, halo, glowing edges, mismatched lighting, "
                      "floating object, deformed, malformed, blurry, low quality")


def integrate_prompt(description, light_from):
    """(positive, negative) of Integrate's repaint: the object (`description`, optional) made to
    belong to the scene with light from `light_from`."""
    described = " ".join(str(description or "").split()).rstrip(".,")
    positive = (f"seamlessly integrated into the scene, consistent lighting from "
                f"{light_phrase(light_from)}, "
                "matching colour grading, natural contact shadows, same sharpness and film grain, "
                "well-formed, high quality, detailed")
    return (f"{described}, {positive}" if described else positive), INTEGRATE_NEGATIVE


PATCH_GREY = (128, 128, 128)  # the flat patch Klein fills in Remove without naming


def patch_pixels(rgba, mask, colour=PATCH_GREY):
    """RGBA bytes with every pixel whose `mask` value is >= 128 set to the opaque `colour`."""
    if len(rgba) != 4 * len(mask):
        raise ValueError(f"{len(rgba)} RGBA bytes do not match a mask of {len(mask)} pixels")
    out = bytearray(rgba)
    patch = bytes(colour) + b"\xff"
    for index, value in enumerate(mask):
        if value >= 128:
            out[index * 4:index * 4 + 4] = patch
    return bytes(out)


CLEANUP_MAX_SIDE = 2048  # Clean up fills at most this long side (MAT works on 512 squares)
CLEANUP_TILE, CLEANUP_OVERLAP = 512, 64
CLEANUP_GROW_RATIO = 0.003  # cables are thin: a little room around what SAM found


def cleanup_size(width, height, max_side=CLEANUP_MAX_SIDE):
    """The working size of Clean up: the picture itself, or scaled to `max_side`."""
    _check_size(width, height)
    if max(width, height) > max_side:
        return fit_long_side(width, height, max_side)
    return width, height


def cleanup_grow(width, height):
    """Pixels the cleanup mask grows at this picture size."""
    return max(2, int(round(CLEANUP_GROW_RATIO * max(width, height))))


def _starts(length, tile, overlap):
    if length <= tile:
        return [0]
    return sorted(set(list(range(0, length - tile, tile - overlap)) + [length - tile]))


def tile_boxes(width, height, tile=CLEANUP_TILE, overlap=CLEANUP_OVERLAP):
    """(x, y, w, h) tiles of at most `tile` px overlapping by `overlap`, covering the picture,
    row by row."""
    _check_size(width, height)
    if not 0 <= overlap < tile:
        raise ValueError(f"overlap must be 0..{tile - 1}, got {overlap}")
    tw, th = min(tile, width), min(tile, height)
    return [(x, y, tw, th) for y in _starts(height, tile, overlap)
            for x in _starts(width, tile, overlap)]


FINISHING_STRENGTH_RANGE = (10, 200)  # percent; 100 is each finishing effect as first tuned


def finishing_settings(effect, strength=100):
    """The filter properties (tone, focus, depth of field) or layer opacity (vignette, grain) of a
    finishing effect at `strength` percent: the filter's own values are scaled, so more is really
    stronger (not only a more opaque layer)."""
    lowest, highest = FINISHING_STRENGTH_RANGE
    s = min(highest, max(lowest, strength)) / 100
    if effect == "tone":  # lifted shadows (gamma above 1) and a lowered white point
        return {"gammavalue": round(1 + 0.4 * s, 3), "outblackvalue": 0,
                "outwhitevalue": round(255 - 5 * s)}
    if effect == "focus":  # unsharp masking: original + amount x (original - blurred by radius)
        return {"amount": round(1.0 * s, 3), "radius": 3}
    if effect == "depth_of_field":
        radius = max(1, round(16 * s))
        return {"horizRadius": radius, "vertRadius": radius, "lockAspect": True}
    if effect == "vignette":
        return {"opacity": min(255, round(120 * s))}
    if effect == "grain":
        return {"opacity": min(255, round(90 * s))}
    raise ValueError(f"unknown finishing effect {effect!r}")


PHOTO_STRENGTH_RANGE = (0.1, 1.0)  # Back to photo: how far the canvas is repainted as a photo
DEFAULT_PHOTO_STRENGTH = 0.5
PHOTO_DENOISE = (0.2, 0.65)  # SDXL's denoise at the lowest and highest strength: above, the
# repaint stops following the picture


def photo_denoise(strength):
    """SDXL's denoise for Back to photo at `strength` (PHOTO_STRENGTH_RANGE, linear)."""
    low, high = PHOTO_STRENGTH_RANGE
    if not low <= strength <= high:
        raise ValueError(f"photo strength must be within {low}..{high}, got {strength}")
    first, last = PHOTO_DENOISE
    return round(first + (last - first) * (strength - low) / (high - low), 3)


PHOTO_PASSES_RANGE = (1, 10)  # Back to photo run again on its own result: a drawing gets closer
# to a photo each time, alternating SDXL and Klein worked best (the user's trials)


def photo_passes(first, count, alternate=False):
    """The model of each Back to photo pass: `first` ("sdxl" or "klein") `count` times, or, when
    alternating, `count` rounds of both models from `first` (5 is 5 SDXL and 5 Klein passes)."""
    low, high = PHOTO_PASSES_RANGE
    if not low <= count <= high:
        raise ValueError(f"passes must be within {low}..{high}, got {count}")
    families = ("sdxl", "klein")
    if first not in families:
        raise ValueError(f"model must be one of {families}, got {first!r}")
    other = families[1 - families.index(first)]
    return [first, other] * count if alternate else [first] * count
