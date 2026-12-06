"""Light Lab's pure parts: lights, their colour, the presets by family and the field each light
casts on the picture (pure Python, stdlib only).

A light comes from a direction (as the photo is seen) at an elevation, with an intensity, a
hardness (soft to hard falloff) and a colour (a kelvin temperature or an RGB gel). A setup is up
to three lights (key, fill, rim) plus an ambient fill and a shadow depth. Light layers draw each
light as a coloured layer whose transparency is `light_field` (worked out on a small grid; light
is smooth, the caller scales it up); the AI relight sends `relight_phrase` to FLUX.2 Klein.
"""
from dataclasses import dataclass, replace
import math

DIRECTIONS = ("left", "right", "top", "bottom", "top_left", "top_right", "bottom_left",
              "bottom_right", "front", "back")
_VECTORS = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1),
            "top_left": (-1, -1), "top_right": (1, -1), "bottom_left": (-1, 1),
            "bottom_right": (1, 1)}
ROLES = ("key", "fill", "rim")
MAX_LIGHTS = 3
KELVIN_RANGE = (1000, 12000)
FIELD_SIDE = 256  # the long side of the grid a light field is worked out on
REGIONS = ("whole", "subject", "background", "selection")

_WORDS = {"left": "from the left", "right": "from the right", "top": "from above",
          "bottom": "from below", "top_left": "from the upper left", "top_right": "from the upper right",
          "bottom_left": "from the lower left", "bottom_right": "from the lower right",
          "front": "from the front", "back": "from behind, as a rim around the outline"}


@dataclass(frozen=True)
class Light:
    role: str = "key"
    direction: str = "left"
    elevation: int = 30  # degrees: 0 grazing, 90 straight overhead (flat)
    intensity: float = 0.6  # 0..1
    hardness: float = 0.3  # 0 soft, 1 hard
    kelvin: int = 5500
    colour: tuple = None  # an RGB gel instead of the kelvin colour

    def __post_init__(self):
        if self.role not in ROLES:
            raise ValueError(f"role must be one of {ROLES}, got {self.role!r}")
        if self.direction not in DIRECTIONS:
            raise ValueError(f"direction must be one of {DIRECTIONS}, got {self.direction!r}")
        if not 0 <= self.elevation <= 90:
            raise ValueError(f"elevation must be 0 to 90, got {self.elevation!r}")
        for name in ("intensity", "hardness"):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f"{name} must be 0 to 1, got {getattr(self, name)!r}")
        if not KELVIN_RANGE[0] <= self.kelvin <= KELVIN_RANGE[1]:
            raise ValueError(f"kelvin must be {KELVIN_RANGE[0]} to {KELVIN_RANGE[1]}, got "
                             f"{self.kelvin!r}")
        if self.colour is not None and (len(self.colour) != 3
                                        or not all(0 <= c <= 255 for c in self.colour)):
            raise ValueError(f"colour must be three values 0 to 255, got {self.colour!r}")

    def rgb(self):
        return tuple(self.colour) if self.colour is not None else kelvin_rgb(self.kelvin)


@dataclass(frozen=True)
class Setup:
    lights: tuple = (Light(),)
    ambient: float = 0.1  # 0..1: lifts the shadows evenly
    shadow: float = 0.3  # 0..1: how dark the side away from the key light goes
    mood: str = ""  # words for the AI relight, after the lights

    def __post_init__(self):
        if not 1 <= len(self.lights) <= MAX_LIGHTS:
            raise ValueError(f"a setup has 1 to {MAX_LIGHTS} lights, got {len(self.lights)}")
        for name in ("ambient", "shadow"):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f"{name} must be 0 to 1, got {getattr(self, name)!r}")

    def key(self):
        return next((light for light in self.lights if light.role == "key"), self.lights[0])


def kelvin_rgb(kelvin):
    """The colour of a light at `kelvin` (Tanner Helland's fit of the black-body curve)."""
    t = max(KELVIN_RANGE[0], min(KELVIN_RANGE[1], kelvin)) / 100

    def clamp(value):
        return max(0, min(255, round(value)))
    if t <= 66:
        red = 255
        green = 99.4708025861 * math.log(t) - 161.1195681661
        blue = 0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        red = 329.698727446 * (t - 60) ** -0.1332047592
        green = 288.1221695283 * (t - 60) ** -0.0755148492
        blue = 255
    return clamp(red), clamp(green), clamp(blue)


def field_size(width, height, side=FIELD_SIDE):
    """The small grid a field is worked out on, with the picture's proportions."""
    scale = min(1.0, side / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


def _rim(subject, w, h, band):
    """The subject's outline band (`band` cells wide) as 0..1 values; where the frame cuts the
    subject there is no outline (beyond the frame counts as inside)."""
    inside = [v >= 128 for v in subject]
    eroded = inside[:]
    for _ in range(band):
        nxt = eroded[:]
        for y in range(h):
            for x in range(w):
                i = y * w + x
                if eroded[i] and not ((x == 0 or eroded[i - 1]) and (x == w - 1 or eroded[i + 1])
                                      and (y == 0 or eroded[i - w])
                                      and (y == h - 1 or eroded[i + w])):
                    nxt[i] = False
        eroded = nxt
    return [1.0 if a and not b else 0.0 for a, b in zip(inside, eroded)]


def light_field(light, w, h, depth=None, subject=None):
    """How much of `light` reaches each cell of a w x h grid, as gray bytes (255: all of it).

    Directional lights fall off across the picture away from their side; elevation flattens the
    falloff (overhead light reaches everything alike); hardness steepens it. Front light is even,
    a little brighter in the middle. Back light is a rim: the subject's outline band when there is
    a subject (gray bytes, >= 128 inside), else the picture's edges. `depth` (gray bytes, near is
    bright) gives near things more light than far ones."""
    n = w * h
    for name, values in (("depth", depth), ("subject", subject)):
        if values is not None and len(values) != n:
            raise ValueError(f"{name} must have w * h = {n} values, got {len(values)}")
    flat = light.elevation / 90 * 0.7
    gain = 1 + 4 * light.hardness
    if light.direction == "back" and subject is not None:
        values = _rim(subject, w, h, max(1, round(0.01 * max(w, h) * (2 - light.hardness))))
    else:
        values = []
        dx, dy = _VECTORS.get(light.direction, (0, 0))
        norm = math.hypot(dx, dy) or 1
        for y in range(h):
            v = 2 * (y + 0.5) / h - 1
            for x in range(w):
                u = 2 * (x + 0.5) / w - 1
                r = min(1.0, math.hypot(u, v) / math.sqrt(2))
                if light.direction == "front":
                    base = 1 - 0.4 * r
                elif light.direction == "back":
                    base = r
                else:
                    base = ((u * dx + v * dy) / norm + 1) / 2
                base = base * (1 - flat) + 0.75 * flat
                values.append(min(1.0, max(0.0, (base - 0.5) * gain + 0.5)))
    if depth is not None:
        values = [f * (0.4 + 0.6 * d / 255) for f, d in zip(values, depth)]
    return bytes(round(255 * f) for f in values)


def split_field(field):
    """(bright, dark) of a light's field around its mean, as gray bytes: how much more than
    average arrives (0 at the mean, 255 at the brightest) and how much less (0 at the mean, 255
    at the darkest). Light layers brighten only the first and darken only the second, so the
    picture's average exposure stays and the light shapes it instead of fogging it."""
    if not field:
        return b"", b""
    mean = sum(field) / len(field)
    top, bottom = max(field), min(field)
    up, down = max(1e-6, top - mean), max(1e-6, mean - bottom)
    bright = bytes(round(255 * max(0.0, v - mean) / up) for v in field)
    dark = bytes(round(255 * max(0.0, mean - v) / down) for v in field)
    return bright, dark


def shadow_field(key_field, shadow, ambient=0.0):
    """The shadow side of the key light: below its mean, darkened by `shadow`; the ambient fill
    opens it (`ambient` 1 leaves no shadow)."""
    _, dark = split_field(key_field)
    depth = shadow * (1 - ambient)
    return bytes(round(depth * v) for v in dark)


def relight_phrase(setup, words=""):
    """The lighting FLUX.2 Klein is asked for: each light in words, then the mood and `words`."""
    parts = []
    for light in setup.lights:
        hard = "hard" if light.hardness >= 0.6 else "soft" if light.hardness <= 0.3 else "medium"
        colour = (f"coloured rgb{tuple(light.colour)}" if light.colour is not None
                  else f"{_temperature(light.kelvin)} ({light.kelvin} K)")
        strong = "strong" if light.intensity >= 0.7 else "gentle" if light.intensity <= 0.3 else ""
        parts.append(" ".join(filter(None, [f"a {strong}".strip() if strong else "a", hard, colour,
                                            f"{light.role} light", _WORDS[light.direction]]))
                     + ("" if light.direction in ("front", "back")
                        else f" at {light.elevation} degrees of elevation"))
    if setup.shadow >= 0.6:
        parts.append("deep shadows")
    elif setup.shadow <= 0.2:
        parts.append("open, light shadows")
    for extra in (setup.mood, words):
        extra = " ".join(str(extra or "").split()).strip(" ,.")
        if extra:
            parts.append(extra)
    return "; ".join(parts)


def _temperature(kelvin):
    if kelvin < 2500:
        return "very warm orange"
    if kelvin < 4000:
        return "warm"
    if kelvin < 6000:
        return "neutral daylight"
    if kelvin < 8000:
        return "cool"
    return "cold blue"


ICLIGHT_AREA = 512 * 1024  # IC-Light is SD 1.5: about half a megapixel, the long side at most 1024
_ICLIGHT_POSITIONS = {"left": "Left Light", "right": "Right Light", "top": "Top Light",
                      "bottom": "Bottom Light", "top_left": "Top Left Light",
                      "top_right": "Top Right Light", "bottom_left": "Bottom Left Light",
                      "bottom_right": "Bottom Right Light"}


def iclight_size(width, height):
    """IC-Light's working size for a `width` x `height` picture: its proportions, multiples of 64,
    about ICLIGHT_AREA pixels, each side between 256 and 1024."""
    scale = min(1024 / max(width, height), math.sqrt(ICLIGHT_AREA / (width * height)))
    return tuple(max(256, min(1024, round(side * scale / 64) * 64)) for side in (width, height))


TRANSFER_SPREAD = 6  # the light transfer smooths over this many of the relit picture's pixels


def transfer_radius(width, engine_width):
    """The light transfer's radius (px of the `width` photo) for a relit picture `engine_width`
    wide: its pixels scaled up are soft and carry the model's own details, so the light is
    smoothed over TRANSFER_SPREAD of them and the photo's detail finer than that comes back."""
    return max(2, round(TRANSFER_SPREAD * width / engine_width))


def iclight_position(direction):
    """The IC-Light LightSource gradient for a light from `direction`; None for front or back,
    which no gradient draws (IC-Light then starts from noise)."""
    return _ICLIGHT_POSITIONS.get(direction)


def iclight_prompt(setup, words=""):
    """IC-Light's prompt: the light in words (relight_phrase) and a photo's quality words."""
    return f"{relight_phrase(setup, words)}, best quality, photo"


def relight_instruction(phrase):
    """The whole instruction: the new light, everything else kept."""
    phrase = " ".join(str(phrase or "").split()).strip(" .")
    if not phrase:
        raise ValueError("a relight needs its light")
    return (f"Relight image 1 with {phrase}. Keep the people, their faces and identity, the "
            "objects, the composition, the textures and the camera exactly unchanged; change "
            "only the lighting, the shadows and the colour of the light.")


def _l(role="key", direction="left", elevation=30, intensity=0.6, hardness=0.3, kelvin=5500,
       colour=None):
    return Light(role, direction, elevation, intensity, hardness, kelvin, colour)


def _s(*lights, ambient=0.1, shadow=0.3, mood=""):
    return Setup(tuple(lights), ambient, shadow, mood)


PRESETS = {
    "time": {
        "sunrise": _s(_l(direction="left", elevation=8, intensity=0.6, kelvin=2600),
                      ambient=0.15, shadow=0.35, mood="early sunrise, soft pink and gold sky light"),
        "morning": _s(_l(direction="top_left", elevation=30, kelvin=4500), ambient=0.15,
                      mood="fresh morning light"),
        "midday": _s(_l(direction="top", elevation=80, intensity=0.7, hardness=0.7, kelvin=5800),
                     ambient=0.1, shadow=0.5, mood="harsh midday sun"),
        "golden_hour": _s(_l(direction="left", elevation=12, intensity=0.75, kelvin=3000),
                          _l("rim", "back", 10, 0.5, 0.4, 3200), ambient=0.1, shadow=0.35,
                          mood="golden hour sunlight"),
        "sunset": _s(_l(direction="right", elevation=5, intensity=0.7, kelvin=2200),
                     ambient=0.08, shadow=0.5, mood="red-orange sunset light"),
        "blue_hour": _s(_l(direction="top", elevation=50, intensity=0.4, hardness=0.1,
                           kelvin=9500), ambient=0.25, shadow=0.2, mood="blue hour twilight"),
        "moonlight": _s(_l(direction="top_right", elevation=40, intensity=0.35, hardness=0.4,
                           kelvin=10000), ambient=0.05, shadow=0.7, mood="night, cold moonlight"),
        "street_lights": _s(_l(direction="top_left", elevation=55, intensity=0.6, kelvin=2000),
                            _l("fill", "right", 30, 0.25, 0.2, 9000), ambient=0.03, shadow=0.7,
                            mood="night lit by sodium street lights"),
    },
    "weather": {
        "clear_sun": _s(_l(direction="top_left", elevation=45, intensity=0.7, hardness=0.7,
                           kelvin=5600), shadow=0.45, mood="clear sunny day"),
        "overcast": _s(_l(direction="top", elevation=85, intensity=0.4, hardness=0.0, kelvin=6800),
                       ambient=0.3, shadow=0.1, mood="overcast sky, soft shadowless light"),
        "fog": _s(_l(direction="front", elevation=60, intensity=0.3, hardness=0.0, kelvin=7000),
                  ambient=0.4, shadow=0.05, mood="dense fog, diffused hazy light"),
        "rain": _s(_l(direction="top", elevation=80, intensity=0.3, hardness=0.0, kelvin=7500),
                   ambient=0.2, shadow=0.2, mood="rainy day, wet reflections"),
        "storm": _s(_l(direction="top_right", elevation=60, intensity=0.4, hardness=0.5,
                       kelvin=8500), ambient=0.05, shadow=0.7, mood="dark storm clouds"),
        "snow": _s(_l(direction="top", elevation=70, intensity=0.5, hardness=0.1, kelvin=7500),
                   _l("fill", "bottom", 20, 0.3, 0.0, 8000), ambient=0.3, shadow=0.1,
                   mood="bright snow light bouncing from below"),
    },
    "studio": {
        "rembrandt": _s(_l(direction="top_left", elevation=45, intensity=0.75, hardness=0.5),
                        ambient=0.05, shadow=0.6, mood="Rembrandt lighting, a small triangle of "
                                                       "light on the shadowed cheek"),
        "butterfly": _s(_l(direction="top", elevation=60, intensity=0.7, hardness=0.4),
                        _l("fill", "bottom", 20, 0.25, 0.1), ambient=0.1, shadow=0.35,
                        mood="butterfly (paramount) lighting, a shadow under the nose"),
        "loop": _s(_l(direction="top_left", elevation=35, intensity=0.7, hardness=0.4),
                   _l("fill", "right", 20, 0.25, 0.1), ambient=0.1, shadow=0.4,
                   mood="loop lighting"),
        "split": _s(_l(direction="left", elevation=5, intensity=0.8, hardness=0.6),
                    ambient=0.02, shadow=0.8, mood="split lighting, half of the face in shadow"),
        "broad": _s(_l(direction="left", elevation=30, intensity=0.7, hardness=0.3),
                    ambient=0.15, shadow=0.3, mood="broad lighting"),
        "short": _s(_l(direction="right", elevation=30, intensity=0.7, hardness=0.4),
                    ambient=0.08, shadow=0.5, mood="short lighting"),
        "clamshell": _s(_l(direction="top", elevation=50, intensity=0.65, hardness=0.1),
                        _l("fill", "bottom", 25, 0.4, 0.1), ambient=0.2, shadow=0.15,
                        mood="clamshell beauty lighting"),
        "rim": _s(_l(direction="front", elevation=30, intensity=0.3, hardness=0.2),
                  _l("rim", "back", 20, 0.8, 0.6, 6500), ambient=0.05, shadow=0.6,
                  mood="bright rim light outlining the subject"),
        "back": _s(_l("key", "back", 20, 0.8, 0.3), ambient=0.1, shadow=0.7,
                   mood="backlit, the subject against the light"),
        "high_key": _s(_l(direction="front", elevation=40, intensity=0.7, hardness=0.0,
                          kelvin=6000), ambient=0.4, shadow=0.0, mood="bright high-key lighting"),
        "low_key": _s(_l(direction="left", elevation=25, intensity=0.6, hardness=0.6),
                      ambient=0.0, shadow=0.85, mood="dark low-key lighting"),
    },
    "indoor": {
        "window": _s(_l(direction="left", elevation=20, intensity=0.7, hardness=0.2, kelvin=6000),
                     ambient=0.1, shadow=0.45, mood="soft light from a large window"),
        "lamp": _s(_l(direction="top_right", elevation=30, intensity=0.6, hardness=0.4,
                      kelvin=2700), ambient=0.05, shadow=0.6, mood="warm table lamp light"),
        "candle": _s(_l(direction="bottom_left", elevation=10, intensity=0.55, hardness=0.3,
                        kelvin=1800), ambient=0.0, shadow=0.85, mood="flickering candlelight"),
        "fireplace": _s(_l(direction="left", elevation=10, intensity=0.65, hardness=0.3,
                           kelvin=1900), ambient=0.03, shadow=0.75, mood="glow of a fireplace"),
        "office": _s(_l(direction="top", elevation=85, intensity=0.5, hardness=0.1, kelvin=4200,
                        colour=(225, 245, 225)), ambient=0.3, shadow=0.1,
                     mood="flat fluorescent office light"),
        "spotlight": _s(_l(direction="top", elevation=70, intensity=0.9, hardness=0.9),
                        ambient=0.0, shadow=0.9, mood="a theatre stage spotlight"),
    },
    "cinematic": {
        "noir": _s(_l(direction="left", elevation=35, intensity=0.8, hardness=0.9, kelvin=6000),
                   ambient=0.0, shadow=0.9, mood="film noir, venetian blind shadows"),
        "neon": _s(_l(direction="left", elevation=20, intensity=0.7, hardness=0.4,
                      colour=(255, 40, 200)),
                   _l("fill", "right", 20, 0.6, 0.4, colour=(40, 220, 255)),
                   ambient=0.05, shadow=0.6, mood="magenta and cyan neon lights at night"),
        "teal_orange": _s(_l(direction="left", elevation=25, intensity=0.65, kelvin=3000),
                          _l("fill", "right", 25, 0.4, 0.2, colour=(40, 140, 160)),
                          ambient=0.05, shadow=0.45, mood="teal and orange film grading"),
        "horror": _s(_l(direction="bottom", elevation=15, intensity=0.75, hardness=0.7,
                        kelvin=4500), ambient=0.0, shadow=0.85, mood="horror, lit from below"),
        "scifi": _s(_l(direction="right", elevation=20, intensity=0.7, hardness=0.6,
                       colour=(80, 160, 255)),
                    _l("rim", "back", 20, 0.6, 0.6, colour=(120, 255, 220)),
                    ambient=0.05, shadow=0.6, mood="science-fiction, cold glowing lights"),
        "chiaroscuro": _s(_l(direction="top_left", elevation=40, intensity=0.85, hardness=0.6,
                             kelvin=3800), ambient=0.0, shadow=0.95,
                          mood="dramatic chiaroscuro, deep blacks"),
    },
    "gels": {
        "amber": _s(_l(direction="left", intensity=0.6, colour=(255, 170, 60)), mood="warm amber gel"),
        "blue": _s(_l(direction="left", intensity=0.6, colour=(70, 120, 255)), mood="cool blue gel"),
        "magenta": _s(_l(direction="left", intensity=0.6, colour=(230, 50, 200)),
                      mood="magenta gel"),
        "green": _s(_l(direction="left", intensity=0.6, colour=(60, 220, 90)), mood="green gel"),
        "red": _s(_l(direction="left", intensity=0.6, colour=(240, 40, 40)), mood="red gel"),
    },
}


def preset(family, name):
    try:
        return PRESETS[family][name]
    except KeyError:
        raise ValueError(f"unknown preset {family}/{name}") from None


def with_key(setup, **changes):
    """`setup` with its key light changed (the panel's controls)."""
    key = setup.key()
    lights = tuple(replace(light, **changes) if light is key else light for light in setup.lights)
    return replace(setup, lights=lights)


MOOD_KELVIN = 500  # K the key light may move before the preset's mood words no longer fit
MOOD_ELEVATION = 15  # degrees


def mood_fits(base, setup):
    """True while `setup`'s key light still says what `base`'s mood words say: the same gel or
    a colour within MOOD_KELVIN, the sun within MOOD_ELEVATION degrees (direction, intensity and
    hardness do not change a mood)."""
    was, now = base.key(), setup.key()
    return (now.colour == was.colour and abs(now.kelvin - was.kelvin) <= MOOD_KELVIN
            and abs(now.elevation - was.elevation) <= MOOD_ELEVATION)


def fitted_mood(base, setup):
    """`setup` keeping `base`'s mood only while it still fits (a sunset mood under a cold
    9000 K light would contradict it)."""
    return setup if mood_fits(base, setup) else replace(setup, mood="")


def to_dict(setup):
    """A setup as plain data (the user's saved presets)."""
    return {"lights": [{k: (list(v) if isinstance(v, tuple) else v)
                        for k, v in vars(light).items()} for light in setup.lights],
            "ambient": setup.ambient, "shadow": setup.shadow, "mood": setup.mood}


def from_dict(data):
    lights = tuple(Light(**{k: (tuple(v) if k == "colour" and v is not None else v)
                            for k, v in light.items()}) for light in data["lights"])
    return Setup(lights, float(data.get("ambient", 0.1)), float(data.get("shadow", 0.3)),
                 str(data.get("mood", "")))


def load_user_presets(path):
    """The user's saved setups ({name: Setup}) from a JSON file; {} when there is none or it is
    unreadable (a broken file never stops the panel)."""
    import json
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return {str(name): from_dict(value) for name, value in data.items()}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def save_user_preset(path, name, setup):
    """Add or replace the user's setup `name` in the JSON file at `path`."""
    import json
    import os
    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError("a preset needs a name")
    presets = {key: to_dict(value) for key, value in load_user_presets(path).items()}
    presets[name] = to_dict(setup)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(presets, f, indent=1)
    return name
