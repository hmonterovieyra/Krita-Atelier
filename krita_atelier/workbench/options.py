"""Settings for the Krita-native "add object" pipeline (pure Python)."""
from dataclasses import dataclass, field

from .geometry import check_light_side


def _default_color_balance():
    return {"cyan_red_midtones": 6, "magenta_blue_midtones": -9, "cyan_red_highlights": 4,
            "magenta_blue_highlights": -8, "preserve_luminosity": True}


def _default_hsv():
    return {"type": 1, "s": -12, "v": -10}


@dataclass
class ComposeOptions:
    """Defaults come from a composition validated by eye (warm lamp from the upper left).

    color_balance and hsv are property dicts for Krita's "colorbalance" and "hsvadjustment"
    filters; an empty dict skips that filter mask.
    """

    light_from: str = "left"
    shadow_shear: float = 1.6
    shadow_squash: float = 0.22
    shadow_color: tuple = (20, 12, 6)
    cast_opacity: float = 0.7
    cast_blur: int = 7
    contact_height: int = 30
    contact_opacity: float = 0.85
    rim_color: tuple = (255, 170, 80, 230)
    rim_opacity: float = 0.45
    color_balance: dict = field(default_factory=_default_color_balance)
    hsv: dict = field(default_factory=_default_hsv)

    def __post_init__(self):
        check_light_side(self.light_from)
