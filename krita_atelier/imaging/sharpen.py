"""Sharpen: three methods and the Krita filters they become (pure Python).

- high pass (frequency separation): a copy of the picture through Krita's Gaussian high pass,
  in Overlay mode; its opacity is the amount, its radius how fine the detail is;
- unsharp mask: the classic one, a live filter layer (amount, radius, threshold);
- edges only: the same unsharp mask limited to the picture's contours (`edge_mask`), so a sky,
  skin or a wall (smooth areas) keep their smoothness and their noise is not sharpened.

`separation` gives the two layers of the retoucher's frequency separation: low frequency (the
picture blurred) and high frequency (the high pass in Grain merge), which together rebuild the
picture; painting on the low one evens tones and keeps the texture.
"""
from dataclasses import dataclass

METHODS = ("high_pass", "unsharp", "edges")
CONTROLS = ("amount", "radius", "threshold")
RANGES = {"amount": (0, 100), "radius": (1, 20), "threshold": (0, 50)}
UNSHARP_AMOUNT = 1.5  # Krita's unsharp amount at 100
EDGE_LOW, EDGE_HIGH = 6, 24  # levels a pixel differs from its blur: no edge below, full above


@dataclass(frozen=True)
class Sharpen:
    method: str = "high_pass"
    amount: int = 50
    radius: int = 3
    threshold: int = 0

    def __post_init__(self):
        if self.method not in METHODS:
            raise ValueError(f"method must be one of {METHODS}, got {self.method!r}")
        for name in CONTROLS:
            low, high = RANGES[name]
            if not low <= getattr(self, name) <= high:
                raise ValueError(f"{name} must be within {low}..{high}")


@dataclass(frozen=True)
class Layer:
    filter: str
    properties: dict
    blend: str = "normal"
    opacity: int = 255
    area: str = None  # None: everywhere; "edges": the contours only
    copy: bool = False  # a filtered copy of the picture (else a live filter layer)


def layer(s):
    """The Krita layer a setting becomes."""
    if s.method == "high_pass":
        return Layer("gaussianhighpass", {"blurAmount": s.radius}, blend="overlay",
                     opacity=round(255 * s.amount / 100), copy=True)
    properties = {"halfSize": s.radius, "amount": round(UNSHARP_AMOUNT * s.amount / 100, 3),
                  "threshold": s.threshold, "lightnessOnly": True}
    return Layer("unsharp", properties, area="edges" if s.method == "edges" else None)


def rebuild(old, new):
    """Whether going from `old` to `new` needs the layer made again (another method, or the
    high pass copied and filtered again at another radius); otherwise only its filter or its
    opacity changes, live."""
    if old.method != new.method:
        return True
    return new.method == "high_pass" and old.radius != new.radius


def edge_mask(gray, blurred):
    """255 on the contours, 0 on smooth areas, graded between: how far each pixel (`gray`) is
    from its blurred surroundings."""
    if len(gray) != len(blurred):
        raise ValueError("gray and blurred must have the same size")
    span = EDGE_HIGH - EDGE_LOW

    def strength(a, b):
        d = abs(a - b)
        return 0 if d <= EDGE_LOW else 255 if d >= EDGE_HIGH else round(255 * (d - EDGE_LOW) / span)
    return bytes(strength(a, b) for a, b in zip(gray, blurred))


def separation(radius):
    """(low, high): the retoucher's frequency separation at `radius` px."""
    low = Layer("gaussian blur", {"horizRadius": radius, "vertRadius": radius,
                                  "lockAspect": True}, copy=True)
    high = Layer("gaussianhighpass", {"blurAmount": radius}, blend="grain_merge", copy=True)
    return low, high
