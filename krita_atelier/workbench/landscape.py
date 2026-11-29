"""Landscape: the sky, the vegetation and the water of a photo, their colour controls, the sky's
mask refined by colour, and the new skies (pure Python).

Checked on real photos (a street under power lines, a coast): SAM 3.1 finds the sky as one mask
that holds the thin cables and leaves gaps by the poles, finds the trees, grass and water well,
and finds "water" on a street too (the road): the local model is asked first which areas there
are, and the masks are shown to be corrected.
"""
from dataclasses import dataclass

from .face_parts import PartLayer

AREAS = ("sky", "vegetation", "water")
# Checked on a coast and a street: tree, forest and grass at 12 each covered more vegetation
# (19 % of the coast) than tree and grass at 40 (14 %) in 37 s instead of 61; nine concepts at 40
# took 126 s.
CONCEPTS = {"sky": ("sky",), "vegetation": ("tree", "forest", "grass"),
            "water": ("water", "sea")}
MASK_COLOURS = {"sky": (255, 60, 60), "vegetation": (255, 200, 0), "water": (230, 0, 200)}

_CONTROLS = {"sky": ("hue", "saturation", "brightness", "contrast"),
             "vegetation": ("hue", "saturation", "brightness"),
             "water": ("hue", "saturation", "brightness")}
RANGES = {"hue": (-100, 100), "saturation": (-100, 100), "brightness": (-100, 100),
          "contrast": (-100, 100)}
HUE = 0.3  # HSV hue steps per step: 30 at 100, a lean (greener, bluer), not another colour
SATURATION = 0.8
BRIGHTNESS_GAMMA = 0.6
CONTRAST_POINTS = 0.25  # levels moved per contrast step

SKY_DARK = 0.75  # inside SAM's sky, darker than this share of its median lightness: a cable
SKY_NEAR = 45  # around it, this close (RGB distance) to the sky's mean colour: sky SAM missed

# New skies: a catalog by group, each with its words for FLUX.2 Klein (and for its thumbnail)
# and the warmth the rest of the photo leans to with Match the light (colour balance steps, warm
# above zero).
@dataclass(frozen=True)
class Sky:
    key: str
    group: str
    words: str
    warmth: int


SKY_GROUPS = ("day", "golden", "sunset", "night", "weather", "special")
SKIES = (
    Sky("clear", "day", "a clear deep blue sky", 0),
    Sky("clear_light", "day", "a clear pale blue summer sky with soft haze", 0),
    Sky("clouds", "day", "a blue sky with large white cumulus clouds", 0),
    Sky("scattered", "day", "a blue sky with small scattered white clouds", 0),
    Sky("cirrus", "day", "a blue sky with thin high cirrus clouds", 0),
    Sky("towering", "day", "a blue sky with towering white cumulonimbus clouds", 0),
    Sky("morning", "day", "a fresh morning sky, soft light blue with thin wispy clouds and gentle sunlight", 5),
    Sky("midday", "day", "a bright midday sky, deep blue overhead fading to pale blue at the horizon", 0),
    Sky("afternoon", "day", "a late afternoon blue sky with warm white clouds lit from the side", 8),
    Sky("fair_weather", "day", "a summer sky with rows of fluffy fair-weather cumulus clouds over the horizon", 0),
    Sky("mackerel", "day", "a blue sky covered with a field of small rippled altocumulus clouds, a mackerel sky", 0),
    Sky("broken_clouds", "day", "a blue sky with large broken white and grey clouds", -2),
    Sky("lenticular", "day", "a blue sky with smooth lens-shaped lenticular clouds", 0),
    Sky("sun", "day", "a blue sky with the bright sun high in it and a soft glow around it", 5),
    Sky("hazy_summer", "day", "a hazy hot summer sky, milky pale blue with bright glare", 5),
    Sky("tropical_day", "day", "a vivid tropical sky, saturated bright blue with puffy white clouds", 3),
    Sky("mountain", "day", "a deep cobalt blue sky, crisp and very clear as at high altitude", -5),
    Sky("bright_overcast", "day", "a bright thin overcast sky, luminous white with faint cloud texture", -3),
    Sky("overcast", "day", "a soft grey overcast sky", -5),
    Sky("golden_hour", "golden", "a golden hour sky with warm sunlight and soft clouds", 20),
    Sky("sunrise", "golden", "a sunrise sky with pink and gold light on the clouds", 15),
    Sky("pastel", "golden", "a pastel sky in pink, peach and lilac", 10),
    Sky("sunset", "sunset", "a warm orange and pink sunset sky with golden light", 25),
    Sky("fiery", "sunset", "a fiery red and orange sunset sky with dramatic clouds", 30),
    Sky("purple_sunset", "sunset", "a purple and magenta sunset sky", 10),
    Sky("sunset_clear", "sunset", "a clear sunset sky fading from orange to deep blue", 20),
    Sky("blue_hour", "night", "a deep blue hour sky just after sunset", -15),
    Sky("dusk", "night", "a deep blue dusk sky with the last light on the horizon", -15),
    Sky("moon", "night", "a night sky with a bright full moon and thin clouds", -25),
    Sky("stars", "night", "a clear night sky full of stars", -30),
    Sky("milky_way", "night", "a night sky with the Milky Way across it", -30),
    Sky("storm", "weather", "a dramatic dark stormy sky with heavy grey clouds", -10),
    Sky("lightning", "weather", "a dark thunderstorm sky with a lightning bolt", -15),
    Sky("rain", "weather", "a grey rainy sky with low clouds", -10),
    Sky("fog", "weather", "a misty foggy pale sky", -5),
    Sky("snow", "weather", "a white snowy winter sky", -10),
    Sky("rainbow", "special", "a sky after the rain with a rainbow and bright clouds", 0),
    Sky("aurora", "special", "a night sky with green northern lights", -20),
    Sky("dramatic", "special", "a dramatic sky with sunbeams breaking through dark clouds", 5),
)
# The sea's typical states (a new water painted by FLUX.2 Klein, like a new sky).
WATER_GROUPS = ("calm", "waves", "rough")
WATERS = (
    Sky("calm_turquoise", "calm", "a calm clear turquoise sea with gentle ripples", 0),
    Sky("calm_deep", "calm", "a calm deep blue sea with small ripples", 0),
    Sky("glassy", "calm", "a glassy still water surface reflecting the sky", 0),
    Sky("tropical", "calm", "crystal clear tropical water, turquoise over light sand", 0),
    Sky("waves", "waves", "a blue sea with regular rolling waves", 0),
    Sky("surf", "waves", "a sea with breaking surf waves and white foam near the shore", 0),
    Sky("teal_waves", "waves", "a teal and deep blue sea with lively waves", 0),
    Sky("whitecaps", "rough", "a rough windy sea with many whitecaps, deep blue to turquoise", 0),
    Sky("stormy", "rough", "a stormy turbulent sea with big waves and lots of white foam", 0),
    Sky("dark_storm", "rough", "a dark grey-green storm sea with heavy foam and spray", 0),
)
WARMTH_RANGE = (-30, 30)
WARMTH_PER_LEVEL = 40 / 255  # warmth steps per level of red over blue in a sky photo's mean


def controls(area):
    return _CONTROLS[area]


def _check(area, values):
    for control, value in values.items():
        if control not in _CONTROLS[area]:
            raise ValueError(f"{area} has no control {control!r}; it has {_CONTROLS[area]}")
        low, high = RANGES[control]
        if not low <= value <= high:
            raise ValueError(f"{control} must be within {low}..{high}, got {value}")


def _filter(control, value):
    if control == "hue":
        return "hsvadjustment", {"h": round(HUE * value), "s": 0, "v": 0}
    if control == "saturation":
        return "hsvadjustment", {"h": 0, "s": round(SATURATION * value), "v": 0}
    if control == "brightness":
        return "levels", {"gammavalue": round(2 ** (BRIGHTNESS_GAMMA * value / 100), 3)}
    if control == "contrast":
        shift = round(abs(value) * CONTRAST_POINTS)
        if value >= 0:
            return "levels", {"blackvalue": shift, "whitevalue": 255 - shift}
        return "levels", {"outblackvalue": shift, "outwhitevalue": 255 - shift}
    raise ValueError(f"unknown control {control!r}")


def layers(area, values):
    """One PartLayer per control of the area (all of them; a control at zero not shown)."""
    _check(area, values)
    out = []
    for control in _CONTROLS[area]:
        value = values.get(control, 0)
        name, properties = _filter(control, value)
        out.append(PartLayer(control, name, properties, 255, bool(value)))
    return out


def _lum(r, g, b):
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def refine_sky(bgra, mask, band):
    """255 where the sky is: inside SAM's mask what is not much darker than the sky (cables,
    dark poles leave), and in the band around it what has the sky's colour (gaps by the poles
    join). One byte per pixel in `mask` and `band`."""
    if len(bgra) != 4 * len(mask) or len(band) != len(mask):
        raise ValueError("bgra must hold four bytes per mask byte, band one")
    inside = [i for i, m in enumerate(mask) if m >= 128]
    if not inside:
        return bytes(len(mask))
    lights = sorted(_lum(bgra[4 * i + 2], bgra[4 * i + 1], bgra[4 * i]) for i in inside)
    limit = SKY_DARK * lights[len(lights) // 2]
    out = bytearray(len(mask))
    kept = []
    for i in inside:
        r, g, b = bgra[4 * i + 2], bgra[4 * i + 1], bgra[4 * i]
        if _lum(r, g, b) >= limit:
            out[i] = 255
            kept.append((r, g, b))
    if not kept:
        return bytes(out)
    mean = tuple(sum(p[k] for p in kept) / len(kept) for k in range(3))
    near = SKY_NEAR ** 2
    for i, inside_band in enumerate(band):
        if inside_band < 128 or mask[i] >= 128:
            continue
        r, g, b = bgra[4 * i + 2], bgra[4 * i + 1], bgra[4 * i]
        if (r - mean[0]) ** 2 + (g - mean[1]) ** 2 + (b - mean[2]) ** 2 < near:
            out[i] = 255
    return bytes(out)


def cover_thin(sky, near, thick):
    """`sky` with the thin gaps in it filled: what is not sky but lies `near` it and is not
    `thick` joins it. A cable (SAM's sky and refine_sky both leave it out) and the lines a clean
    up leaves of it then get no line through a new sky; poles, lamps, roofs (thick) stay in
    front. One byte per pixel each."""
    if not len(sky) == len(near) == len(thick):
        raise ValueError("sky, near and thick must have the same size")
    return bytes(255 if k < 128 and n >= 128 else s for s, n, k in zip(sky, near, thick))


def join_cleaned(bgra, local, mask, changed, near):
    """The sky's mask with what a clean up removed after the sky was found: a pixel that
    `changed` since then, lies `near` the sky and now has the sky's colour around it (`local`,
    the sky's mean near each pixel) joins. One byte per pixel in the masks, four in the images."""
    if len(bgra) != 4 * len(mask) or len(local) != len(bgra) or not (
            len(changed) == len(near) == len(mask)):
        raise ValueError("bgra and local need four bytes per mask byte, changed and near one")
    near_colour = SKY_NEAR ** 2
    out = bytearray(mask)
    for i, m in enumerate(mask):
        if m >= 128 or changed[i] < 128 or near[i] < 128:
            continue
        k = 4 * i
        if sum((bgra[k + c] - local[k + c]) ** 2 for c in range(3)) < near_colour:
            out[i] = 255
    return bytes(out)


def sky_fringe(bgra, new, old, matte, core):
    """The New sky layer at the sky's edge: in the `core` the new sky itself; where the `matte`
    says a pixel is part old sky (a fringe around tree tops and cables, a gap between leaves)
    the pixel with its old sky (`old`, the old sky's colour near it) traded for the new, at the
    matte as alpha, so only that part changes; elsewhere transparent. Four bytes a pixel in the
    images, one in `matte` and `core`."""
    out = bytearray(len(bgra))
    for i, a in enumerate(matte):
        k = 4 * i
        if core[i]:
            out[k:k + 3] = new[k:k + 3]
            out[k + 3] = 255
        elif a:
            for c in range(3):
                out[k + c] = max(0, min(255, bgra[k + c] + new[k + c] - old[k + c]))
            out[k + 3] = a
    return bytes(out)


_CATALOGS = {"sky": SKIES, "water": WATERS}


def catalog(area):
    """The looks a new sky or a new water can take."""
    if area not in _CATALOGS:
        raise ValueError(f"only {tuple(_CATALOGS)} have a catalog, not {area!r}")
    return _CATALOGS[area]


def look(area, key):
    for entry in catalog(area):
        if entry.key == key:
            return entry
    raise ValueError(f"{area} must be one of {tuple(e.key for e in catalog(area))}, got {key!r}")


def sky_words(key):
    return look("sky", key).words


def sky_warmth(key):
    return look("sky", key).warmth


def warmth_of(rgb):
    """The warmth a photo of a sky gives the rest of the photo: its mean's red over its blue."""
    r, _g, b = rgb
    low, high = WARMTH_RANGE
    return max(low, min(high, round((r - b) * WARMTH_PER_LEVEL)))
