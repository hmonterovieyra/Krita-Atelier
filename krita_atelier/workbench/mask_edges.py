"""Refine edge: the steps that feather, harden or shift a mask's edge (pure Python).

A mask is one byte per pixel (0 outside, 255 inside, in between a soft edge). The blurs are done
by the caller (Krita's Gaussian blur on the mask layer); here are their sizes and the tables
that turn a blurred mask into a grown, shrunk or harder one. The steps go in a fixed order: shift
the edge (blur, then a table), feather it (blur), then harden it (a table): hardness hardens a
feathered or brushed-soft edge.
"""

RANGES = {"feather": (0, 100), "hardness": (0, 100), "shift": (-100, 100)}
CONTROLS = ("feather", "hardness", "shift")
FEATHER_SHARE = 0.02  # blur radius at feather 100: this share of the mask's long side
SHIFT_SHARE = 0.015  # how far the edge moves at shift 100: this share of the long side
STEEPEST = 10  # the edge's slope at hardness 100 (1 at 0): almost a hard cut
SHIFT_LEVEL = 32  # after the shift's blur, this much cover counts as inside (grow) or what
# lacks this much to full cover counts as outside (shrink)
MIN_BLUR = 2  # px: the smallest blur radius


def check(values):
    for control, value in values.items():
        if control not in RANGES:
            raise ValueError(f"unknown edge control {control!r}; expected one of {CONTROLS}")
        low, high = RANGES[control]
        if not low <= value <= high:
            raise ValueError(f"{control} must be within {low}..{high}, got {value}")


def _radius(long_side, share, value):
    return max(MIN_BLUR, round(long_side * share * abs(value) / 100))


def hardness_table(amount):
    """A table that steepens the edge around its middle (128): soft parts go in or out."""
    slope = 1 + (STEEPEST - 1) * amount / 100
    return bytes(max(0, min(255, round((v - 128) * slope + 128))) for v in range(256))


def shift_table(value):
    """After a blur, the table that grows the mask (`value` > 0: a little cover is inside) or
    shrinks it (< 0: what is not almost fully covered is outside), keeping a soft edge."""
    if value > 0:
        return bytes(min(255, v * 255 // SHIFT_LEVEL) for v in range(256))
    edge = 255 - SHIFT_LEVEL
    return bytes(0 if v <= edge else min(255, (v - edge) * 255 // SHIFT_LEVEL) for v in range(256))


def steps(values, long_side):
    """[("blur", radius) or ("table", 256 bytes)] that refine a mask of `long_side` px."""
    check(values)
    out = []
    shift = values.get("shift", 0)
    if shift:
        out += [("blur", _radius(long_side, SHIFT_SHARE, shift)), ("table", shift_table(shift))]
    if values.get("feather", 0):
        out.append(("blur", _radius(long_side, FEATHER_SHARE, values["feather"])))
    if values.get("hardness", 0):
        out.append(("table", hardness_table(values["hardness"])))
    return out


FOLLOW_SHARE = 0.02  # Follow the photo: the band around the edge is this share of the long side
IN_BAND = (8, 247)  # a blurred mask between these is near the edge


def follow_band(long_side):
    """The blur (px) whose soft part is the band where Follow the photo takes BiRefNet's alpha."""
    return max(MIN_BLUR, round(long_side * FOLLOW_SHARE))


def follow(base, near, alpha):
    """Follow the photo: the mask `base` with BiRefNet's `alpha` in the band around its edge
    (where `near`, the mask blurred by follow_band, is neither fully in nor out); the core and the
    far outside keep `base`. BiRefNet finds the salient object: when the inverted alpha agrees
    better with `base` over the band (a mask of the sky around a tower), it is used inverted."""
    if not len(base) == len(near) == len(alpha):
        raise ValueError("the mask, its blur and the alpha must be the same size")
    low, high = IN_BAND
    band = [i for i, value in enumerate(near) if low <= value <= high]
    if not band:
        return base
    direct = sum(abs(alpha[i] - base[i]) for i in band)
    inverted = sum(abs(255 - alpha[i] - base[i]) for i in band)
    source = alpha if direct <= inverted else bytes(255 - value for value in alpha)
    out = bytearray(base)
    for i in band:
        out[i] = source[i]
    return bytes(out)


FOLLOW_GROW = 0.15  # Follow the photo crops the mask's box grown by this share of its size


def crop_box(mask, width, height, grow=FOLLOW_GROW):
    """(x, y, w, h) of what `mask` (width x height bytes) covers, grown by `grow` of its own
    size on each side and kept inside; None when the mask is empty. BiRefNet then sees the object
    of the mask, not whatever else in the photo stands out more."""
    left, right, rows = width, -1, []
    for y in range(height):
        row = bytes(mask[y * width:(y + 1) * width])
        if row.count(0) == width:
            continue
        rows.append(y)
        left = min(left, width - len(row.lstrip(b"\0")))
        right = max(right, len(row.rstrip(b"\0")) - 1)
    if not rows:
        return None
    x, y = left, rows[0]
    w, h = right - x + 1, rows[-1] - y + 1
    mx, my = round(w * grow), round(h * grow)
    x0, y0 = max(0, x - mx), max(0, y - my)
    return x0, y0, min(width, x + w + mx) - x0, min(height, y + h + my) - y0
