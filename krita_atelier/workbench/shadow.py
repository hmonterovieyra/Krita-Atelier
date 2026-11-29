"""A contact shadow without a model, for Integrate (pure Python, one byte per pixel).

No local learned shadow generator has a ComfyUI node (the research checked MultiShadow,
DESOBAv2, GPSDiffusion), so the shadow is drawn: every pixel of the object, at its height above
the object's base, is cast on the ground away from the light (a side light lays it long and
flat, seen in perspective; a back light brings it toward the viewer; a front light below sends
it back), fading with that height; a short dark contact always sits under the base. The caller
blurs it and keeps it off the object itself.
"""
from .geometry import LIGHT_SIDES

LENGTH = 0.8  # a side light lays the shadow this many object heights long
FLAT = 0.22  # ... and this many heights deep: the ground seen in perspective
BACK = 0.35  # a light from behind or from the front below: the shadow this many heights long
FADE = 0.7  # the shadow loses this share of its strength from the base to the top's shadow
CONTACT = 0.04  # the contact under the base: this many object heights deep
BASE = 0.1  # the base: the object's lowest share of its height


def _direction(light):
    """(dx, dy) per unit of height above the base, or None for no cast shadow."""
    return {"left": (LENGTH, -FLAT), "right": (-LENGTH, -FLAT), "behind": (0.0, BACK),
            "bottom": (0.0, -BACK), "top": None}[light]


def cast(mask, width, height, light):
    """The shadow of the object in `mask` (one byte per pixel) lit from `light`
    (geometry.LIGHT_SIDES), at the same size."""
    if light not in LIGHT_SIDES:
        raise ValueError(f"light must be one of {LIGHT_SIDES}, got {light!r}")
    if len(mask) != width * height:
        raise ValueError("the mask must hold width x height bytes")
    rows = [y for y in range(height) if max(mask[y * width:(y + 1) * width]) >= 128]
    out = bytearray(width * height)
    if not rows:
        return bytes(out)
    top, base = rows[0], rows[-1]
    tall = base - top + 1
    step = _direction(light)
    if step is not None:
        dx, dy = step
        for y in range(top, base + 1):
            up = base - y
            value = round(255 * (1 - FADE * up / tall))
            row = mask[y * width:(y + 1) * width]
            sy = round(base + dy * up)
            if not 0 <= sy < height:
                continue
            for x, m in enumerate(row):
                if m >= 128:
                    sx = round(x + dx * up)
                    if 0 <= sx < width and out[sy * width + sx] < value:
                        out[sy * width + sx] = value
    low = [x for y in range(base - max(0, round(BASE * tall)), base + 1)
           for x in range(width) if mask[y * width + x] >= 128]
    if low:
        x0, x1 = min(low), max(low)
        depth = max(1, round(CONTACT * tall))
        for y in range(base - depth, min(height, base + depth + 1)):
            for x in range(x0, x1 + 1):
                out[y * width + x] = 255
    return bytes(out)


def zone(mask, width, height, light):
    """Where the shadow of the object in `mask` falls (`cast`, at any strength): 255 or 0.
    Remove takes it with the object."""
    return bytes(255 if v else 0 for v in cast(mask, width, height, light))
