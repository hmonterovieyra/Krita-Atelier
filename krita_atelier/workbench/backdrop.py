"""Background Studio's pure parts (bytes only, no Krita): the new background's sources, a
gradient, where a photo goes to cover the picture, and the tables that move the subject's colour
towards the new background around it."""
from dataclasses import dataclass

from ..operations.plan import colour_match_tables, mask_outline

SOURCES = ("colour", "gradient", "image", "generated")
STATS_STEP = 4  # light_tables reads every 4th pixel of each 4th row: the statistics stay the same


@dataclass(frozen=True)
class Backdrop:
    """What goes behind the subject: a colour (`first`), a gradient from `first` at the top to
    `second` at the bottom, the user's photo at `path`, or one generated from `text`."""
    kind: str
    first: tuple = (255, 255, 255)
    second: tuple = (255, 255, 255)
    path: str = ""
    text: str = ""


def _check_colour(colour):
    if len(colour) != 3 or any(not 0 <= int(c) <= 255 for c in colour):
        raise ValueError(f"a colour is three values 0..255, got {colour!r}")


def check(backdrop):
    if backdrop.kind not in SOURCES:
        raise ValueError(f"the background source must be one of {SOURCES}, got {backdrop.kind!r}")
    if backdrop.kind in ("colour", "gradient"):
        _check_colour(backdrop.first)
        _check_colour(backdrop.second)
    if backdrop.kind == "image" and not backdrop.path.strip():
        raise ValueError("a background photo needs its file")
    if backdrop.kind == "generated" and not backdrop.text.strip():
        raise ValueError("a generated background needs its description")


def gradient_bgra(width, height, top, bottom):
    """A vertical gradient from `top` to `bottom` (r, g, b), opaque, as BGRA bytes (what an
    ARGB32 QImage holds on a little-endian machine)."""
    rows = []
    for y in range(height):
        t = y / (height - 1) if height > 1 else 0.0
        r, g, b = (int(round(a + (z - a) * t)) for a, z in zip(top, bottom))
        rows.append(bytes((b, g, r, 255)) * width)
    return b"".join(rows)


def cover_box(source_width, source_height, width, height):
    """(x, y, w, h) where a `source` photo goes to cover a `width` x `height` picture, kept in
    proportion and centred: whatever does not fit is cropped."""
    if source_width <= 0 or source_height <= 0:
        raise ValueError("the photo is empty")
    scale = max(width / source_width, height / source_height)
    w, h = max(1, round(source_width * scale)), max(1, round(source_height * scale))
    return (width - w) // 2, (height - h) // 2, w, h


def light_tables(subject, background, mask, width, height, amount):
    """Three 256-byte tables (R, G, B) moving the subject (`mask` >= 128 over `subject`, RGBA
    bytes) towards the new `background` (RGBA bytes) in a ring just outside it, by `amount`
    (0..1); None when there is no subject or no room around it."""
    if not len(subject) == len(background) == len(mask) * 4 == width * height * 4:
        raise ValueError("the subject, the background and the mask must be the same size")
    ring = mask_outline(mask, width, height,
                        thickness=max(2, int(round(0.08 * max(width, height)))))
    inside, around = [], []
    for y in range(0, height, STATS_STEP if height > 64 else 1):
        for x in range(0, width, STATS_STEP if width > 64 else 1):
            i = y * width + x
            if mask[i] >= 128:
                inside.append(tuple(subject[i * 4:i * 4 + 3]))
            elif ring[i]:
                around.append(tuple(background[i * 4:i * 4 + 3]))
    if not inside or not around:
        return None
    return colour_match_tables(inside, around, amount)
