"""Develop: tone controls for a photo and the Krita filters they become (pure Python).

Each control maps to one of Krita's own filters, so the result is a live filter layer that stays
editable and works at the document's depth:

- brightness and contrast: Levels (gamma, and the input or output black and white points);
- shadows: Levels with a gamma above 1, limited to the dark areas;
- highlights: Levels with a lower output white, limited to the bright areas;
- local contrast: Unsharp mask with a large radius (the "HDR" look);
- detail: Unsharp mask with a small radius (textures: the gritty HDR look);
- vibrance: HSV saturation.

The dark and bright areas are graded masks made from a blurred luminance of the picture
(`area_mask`), so the change fades in instead of following hard edges.
"""
import math
from dataclasses import dataclass, fields

CONTROLS = ("brightness", "contrast", "shadows", "highlights", "local_contrast", "detail",
            "vibrance")
RANGES = {"brightness": (-100, 100), "contrast": (-100, 100), "shadows": (0, 100),
          "highlights": (0, 100), "local_contrast": (0, 100), "detail": (0, 100),
          "vibrance": (-100, 100)}

CONTRAST_POINTS = 0.5  # levels moved per contrast step (100 -> black 50, white 205)
SHADOW_GAMMA = 1.2  # extra gamma at shadows 100
HIGHLIGHT_COMPRESSION = 0.3  # share of the white point taken back at highlights 100
LOCAL_CONTRAST_AMOUNT = 0.8  # unsharp amount at local contrast 100
LOCAL_CONTRAST_RADIUS = 60  # unsharp half size = long side / this (a radius of the large scale)
MIN_LOCAL_RADIUS = 8
DETAIL_AMOUNT = 1.2  # unsharp amount at detail 100
DETAIL_RADIUS = 400  # unsharp half size = long side / this (the scale of textures)
MIN_DETAIL_RADIUS = 2
VIBRANCE_SATURATION = 0.4  # HSV saturation steps per vibrance step

SHADOW_END = 150  # luminance where the shadows area fades out
HIGHLIGHT_START = 140  # luminance where the highlights area starts
AREA_EXPONENT = 1.5  # softer falloff towards the mid tones

# Automatic setting, read from the luminance histogram and the mean saturation.
CLIP_SHARE = 0.005  # share of pixels allowed past the new black and white points
MIN_AUTO_CONTRAST = 10
MAX_AUTO_CONTRAST = 60
DARK_LEVEL, DARK_SHARE, DARK_GAIN = 50, 0.2, 250  # a ramp has ~20 % of its pixels below 50
BRIGHT_LEVEL, BRIGHT_SHARE, BRIGHT_GAIN = 235, 0.05, 300
MAX_AUTO_AREA = 70
TARGET_MEDIAN = 0.47
# A median inside this keeps the brightness; darkening stays gentle, since a bright median is
# often a sunny scene (a daylight street has its median at 167) rather than an overexposure.
NEUTRAL_MEDIAN = (90, 175)
AUTO_BRIGHTNESS = (-20, 60)
AUTO_LOCAL_CONTRAST = 25
TARGET_SATURATION, MAX_AUTO_VIBRANCE = 0.35, 30


@dataclass(frozen=True)
class Develop:
    brightness: int = 0
    contrast: int = 0
    shadows: int = 0
    highlights: int = 0
    local_contrast: int = 0
    detail: int = 0
    vibrance: int = 0

    def __post_init__(self):
        for field in fields(self):
            low, high = RANGES[field.name]
            value = getattr(self, field.name)
            if not low <= value <= high:
                raise ValueError(f"{field.name} must be within {low}..{high}, got {value}")

    def is_neutral(self):
        return all(getattr(self, name) == 0 for name in CONTROLS)


LAYER_KEYS = ("brightness_contrast", "shadows", "highlights", "local_contrast", "detail",
              "vibrance")
_CONTROLS_OF = {"brightness_contrast": ("brightness", "contrast"), "shadows": ("shadows",),
                "highlights": ("highlights",), "local_contrast": ("local_contrast",),
                "detail": ("detail",), "vibrance": ("vibrance",)}


def _levels(dev):
    shift = round(abs(dev.contrast) * CONTRAST_POINTS)
    black, white, out_black, out_white = 0, 255, 0, 255
    if dev.contrast > 0:
        black, white = shift, 255 - shift
    elif dev.contrast < 0:
        out_black, out_white = shift, 255 - shift
    return {"blackvalue": black, "whitevalue": white, "outblackvalue": out_black,
            "outwhitevalue": out_white, "gammavalue": round(2 ** (dev.brightness / 100), 3)}


def shown(dev):
    """{layer key: whether it changes anything} (a layer at zero is hidden: nothing to render)."""
    return {key: any(getattr(dev, name) for name in _CONTROLS_OF[key]) for key in LAYER_KEYS}


def layers(dev, long_side, keep_neutral=False):
    """[(key, Krita filter, properties, area)] in the order they are stacked (bottom first); area
    is None (everywhere), "shadows" or "highlights". Only the controls that are not zero, unless
    `keep_neutral`: then all five, a control at zero with a filter that changes nothing (live
    Develop keeps every layer and only changes its filter)."""
    radius = max(MIN_LOCAL_RADIUS, round(long_side / LOCAL_CONTRAST_RADIUS))
    white = round(255 * (1 - HIGHLIGHT_COMPRESSION * dev.highlights / 100))
    every = [
        ("brightness_contrast", "levels", _levels(dev), None),
        ("shadows", "levels", {"gammavalue": round(1 + SHADOW_GAMMA * dev.shadows / 100, 3)},
         "shadows"),
        ("highlights", "levels", {"outwhitevalue": white}, "highlights"),
        ("local_contrast", "unsharp",
         {"halfSize": radius, "amount": round(LOCAL_CONTRAST_AMOUNT * dev.local_contrast / 100, 3),
          "threshold": 0, "lightnessOnly": True}, None),
        ("detail", "unsharp",
         {"halfSize": max(MIN_DETAIL_RADIUS, round(long_side / DETAIL_RADIUS)),
          "amount": round(DETAIL_AMOUNT * dev.detail / 100, 3), "threshold": 0,
          "lightnessOnly": True}, None),
        ("vibrance", "hsvadjustment",
         {"h": 0, "s": round(dev.vibrance * VIBRANCE_SATURATION), "v": 0}, None)]
    if keep_neutral:
        return every
    visible = shown(dev)
    return [layer for layer in every if visible[layer[0]]]


def _curve(weight):
    return bytes(round(255 * min(1.0, max(0.0, weight(v))) ** AREA_EXPONENT) for v in range(256))


_AREAS = {"shadows": _curve(lambda v: 1 - v / SHADOW_END),
          "highlights": _curve(lambda v: (v - HIGHLIGHT_START) / (255 - HIGHLIGHT_START))}


def area_mask(gray, area):
    """Selection bytes (255 = full effect) of the dark or bright areas of a luminance image."""
    if area not in _AREAS:
        raise ValueError(f"unknown area {area!r}")
    return bytes(gray).translate(_AREAS[area])


def _stats(bgra):
    """(luminance histogram, mean saturation) of BGRA bytes."""
    histogram = [0] * 256
    saturation = 0.0
    for i in range(0, len(bgra) - 3, 4):
        b, g, r = bgra[i], bgra[i + 1], bgra[i + 2]
        histogram[(54 * r + 183 * g + 19 * b) >> 8] += 1  # Rec. 709 weights in 1/256
        high = max(r, g, b)
        if high:
            saturation += (high - min(r, g, b)) / high
    count = sum(histogram)
    return histogram, saturation / count if count else 0.0


def _percentile(histogram, share):
    target, seen = share * sum(histogram), 0
    for value, count in enumerate(histogram):
        seen += count
        if seen > target:
            return value
    return 255


def _share(histogram, low, high):
    return sum(histogram[low:high + 1]) / sum(histogram)


def _clamp(value, low, high):
    return max(low, min(high, int(round(value))))


def auto(bgra):
    """The controls for a picture (BGRA bytes of a thumbnail): stretch the levels without
    clipping, lift shadows and recover highlights when many pixels sit there, correct the
    brightness when the median is far from the middle, a little local contrast, and vibrance
    when the colours are dull."""
    if len(bgra) < 4:
        raise ValueError("auto needs at least one pixel")
    histogram, saturation = _stats(bgra)
    low, high = _percentile(histogram, CLIP_SHARE), _percentile(histogram, 1 - CLIP_SHARE)
    contrast = round(min(low, 255 - high) / CONTRAST_POINTS)
    contrast = 0 if contrast < MIN_AUTO_CONTRAST else min(contrast, MAX_AUTO_CONTRAST)
    shadows = _clamp((_share(histogram, 0, DARK_LEVEL - 1) - DARK_SHARE) * DARK_GAIN,
                     0, MAX_AUTO_AREA)
    highlights = _clamp((_share(histogram, BRIGHT_LEVEL + 1, 255) - BRIGHT_SHARE) * BRIGHT_GAIN,
                        0, MAX_AUTO_AREA)
    median = _percentile(histogram, 0.5)
    brightness = 0
    if not NEUTRAL_MEDIAN[0] <= median <= NEUTRAL_MEDIAN[1]:
        m = min(254, max(1, median)) / 255
        gamma = math.log(m) / math.log(TARGET_MEDIAN)  # in ** (1 / gamma) lands on the target
        brightness = _clamp(100 * math.log2(gamma), *AUTO_BRIGHTNESS)
    vibrance = _clamp((TARGET_SATURATION - saturation) * 100, 0, MAX_AUTO_VIBRANCE)
    return Develop(brightness=brightness, contrast=contrast, shadows=shadows,
                   highlights=highlights, local_contrast=AUTO_LOCAL_CONTRAST, vibrance=vibrance)


# HDR looks from one photo: starting points for the sliders. Each starts from Automatic (the
# photo's own exposure and levels) and goes at least this far with the HDR controls; contrast and
# vibrance move by the given steps from Automatic's.
HDR_LOOKS = ("natural", "soft", "vivid", "dramatic", "detail")
_HDR = {  # shadows, highlights, local contrast, detail: at least; contrast, vibrance: steps
    "natural": {"shadows": 45, "highlights": 40, "local_contrast": 55, "detail": 15,
                "contrast": 0, "vibrance": 10},
    "soft": {"shadows": 55, "highlights": 55, "local_contrast": 40, "detail": 0,
             "contrast": -20, "vibrance": 0},
    "vivid": {"shadows": 50, "highlights": 45, "local_contrast": 65, "detail": 25,
              "contrast": 10, "vibrance": 35},
    "dramatic": {"shadows": 75, "highlights": 70, "local_contrast": 90, "detail": 35,
                 "contrast": 20, "vibrance": 15},
    "detail": {"shadows": 60, "highlights": 55, "local_contrast": 60, "detail": 80,
               "contrast": 10, "vibrance": -10},
}


def hdr_look(look, base):
    """The controls of an HDR `look` (HDR_LOOKS) for a photo whose Automatic is `base`."""
    if look not in _HDR:
        raise ValueError(f"unknown HDR look {look!r}; expected one of {HDR_LOOKS}")
    recipe = _HDR[look]
    at_least = {name: max(getattr(base, name), recipe[name])
                for name in ("shadows", "highlights", "local_contrast", "detail")}
    steps = {name: _clamp(getattr(base, name) + recipe[name], *RANGES[name])
             for name in ("contrast", "vibrance")}
    return Develop(brightness=base.brightness, **at_least, **steps)
