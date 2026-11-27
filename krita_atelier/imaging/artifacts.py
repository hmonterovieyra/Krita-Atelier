"""Smooth artifacts: find what is left on a smooth surface (bits of cable in the sky after a
clean-up, spots, seams) and the grain to put back after filling it (pure Python).

A pixel is a spot when it differs strongly from the picture blurred at a small scale ("detail")
while few of the pixels around it have any fine detail at all ("texture"): the sky has almost
none, foliage, brick or asphalt have a lot. The blurring and the differences are done with Qt
by the operation; here they are bytes, one per pixel, combined with C-level byte operations.

Checked on a real picture (a street cleaned with MAT, with cable leftovers in the sky): these
thresholds mark the leftovers in the sky and nothing on the road, the cars or the trees; four
passes of finding and filling catch most of them, the dense bundles are painted by hand.
"""
import random

DETAIL_SCALE = 4  # detail: the luminance against itself shrunk 4 times and grown back
FINE_SCALE = 2  # fine detail, for the texture: thick lines count less at this scale
TEXTURE_SCALE = 32  # the texture is the share of fine-detailed pixels around, at this scale
TEXTURE_CLIP = 4  # fine detail of this many grey levels counts as a fully detailed pixel
DETAIL_MIN = 16  # grey levels off the blurred picture: a line or a spot
TEXTURE_MAX = 102  # share (of 255) of detailed pixels around: from here on it is texture
SOURCE_DETAIL_MAX = 6  # a fill takes its colour only from pixels this smooth (the soft halo
# around a line is darker than the sky and below DETAIL_MIN: it tinted the fill grey)
# The rough pixels are grown by GROW_SCALE too, so the halo of a line goes with it (growing by 8
# gave the same colours with blockier patches; not excluding them gave grey patches).
GROW_SCALE = 4  # the spots are grown by about this many pixels, to take their edges too
PASSES = 4  # find and fill again: each fill makes the surroundings of the next spots smooth
WORKING_SIDE = 1536  # long side the picture is searched at
GRAIN_SEED = 11

_TEXTURE = bytes(min(v, TEXTURE_CLIP) * 255 // TEXTURE_CLIP for v in range(256))
_STRONG = bytes(255 if v > DETAIL_MIN else 0 for v in range(256))
_ROUGH = bytes(255 if v > SOURCE_DETAIL_MAX else 0 for v in range(256))
_SMOOTH = bytes(255 if v < TEXTURE_MAX else 0 for v in range(256))
_INSIDE = bytes(255 if v >= 128 else 0 for v in range(256))


def texture_bytes(fine):
    """Share of detail of each pixel (0..255) from its fine detail."""
    return bytes(fine).translate(_TEXTURE)


def _and(*masks):
    value = -1
    for mask in masks:
        value &= int.from_bytes(mask, "big")
    return value.to_bytes(len(masks[0]), "big")


def rough(detail):
    """255 where a pixel has any visible detail (a line, its halo, texture): never a source
    for a fill."""
    return bytes(detail).translate(_ROUGH)


def union(*masks):
    """255 where any of the masks (same size) is 255."""
    value = 0
    for mask in masks:
        value |= int.from_bytes(mask, "big")
    return value.to_bytes(len(masks[0]), "big")


def spots(detail, texture, area=None):
    """255 where a pixel is a spot (strong detail, smooth surroundings) inside the area
    (selection bytes, >= 128 counts), else 0."""
    if len(detail) != len(texture) or (area is not None and len(area) != len(detail)):
        raise ValueError("detail, texture and area must have one byte per pixel")
    if not detail:
        return b""
    masks = [bytes(detail).translate(_STRONG), bytes(texture).translate(_SMOOTH)]
    if area is not None:
        masks.append(bytes(area).translate(_INSIDE))
    return _and(*masks)


def grain_amount(fine, texture):
    """The picture's own grain: the median fine detail of its smooth parts (0 without any)."""
    values = sorted(f for f, t in zip(fine, texture) if t < TEXTURE_MAX)
    return values[len(values) // 2] if values else 0


def grain_bytes(count, amount, seed=GRAIN_SEED):
    """Grey noise around 128 (128 +- amount), for an Overlay over the filled areas."""
    rng = random.Random(seed)
    levels = bytes(128 - amount + (v * (2 * amount + 1)) // 256 for v in range(256))
    return rng.randbytes(count).translate(levels)
