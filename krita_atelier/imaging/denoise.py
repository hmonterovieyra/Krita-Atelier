"""Reduce noise: Krita's wavelet noise reducer as a live filter layer, or a 1x AI model's
cleaned copy dosed by its opacity (pure Python).

Measured on a real crop with sensor-like noise: Krita's wavelet reducer at threshold 8 is mild,
20 cleans with the detail kept, 40 starts to wash the picture; its Gaussian noise reducer hardly
touched that noise (it is for isolated specks) and is not offered.
"""
from dataclasses import dataclass

METHODS = ("wavelet", "ai")
STRENGTH_RANGE = (0, 100)
WAVELET_THRESHOLD = 0.4  # wavelet threshold per strength step (50 -> 20)
AI_MODEL = "1xDeNoise_realplksr_otf.safetensors"  # Phhofm, CC BY 4.0 (OpenModelDB)


@dataclass(frozen=True)
class Denoise:
    method: str = "wavelet"
    strength: int = 50

    def __post_init__(self):
        if self.method not in METHODS:
            raise ValueError(f"method must be one of {METHODS}, got {self.method!r}")
        low, high = STRENGTH_RANGE
        if not low <= self.strength <= high:
            raise ValueError(f"strength must be within {low}..{high}")


@dataclass(frozen=True)
class Layer:
    filter: str  # None: the AI's copy (a paint layer)
    properties: dict
    opacity: int


def layer(d):
    if d.method == "ai":
        return Layer(None, {}, round(255 * d.strength / 100))
    return Layer("waveletnoisereducer", {"threshold": round(WAVELET_THRESHOLD * d.strength, 1)},
                 255)


def rebuild(old, new):
    """Another method makes the layer again; the strength only changes its filter or opacity."""
    return old.method != new.method
