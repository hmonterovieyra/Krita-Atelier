"""Progress of an operation across its stages (pure Python, no Krita or PyQt5).

An operation declares its stages (e.g. upload, generate, layers) and reports each one as it
starts; the engine stage also reports sampler steps. The callback receives `ProgressEvent`s;
`overall()` turns one into the advance of the whole operation (stage i of n plus its steps).
"""
from dataclasses import dataclass
from typing import Optional

STAGES = ("upload", "generate", "refine", "upscale", "segment", "masks", "layers")  # each has a "stage.<key>" UI string


@dataclass(frozen=True)
class ProgressEvent:
    stage: str
    index: int  # 0-based position of the stage
    count: int  # stages of the operation
    value: Optional[int] = None  # sampler step, when known
    maximum: Optional[int] = None

    @property
    def determinate(self):
        return bool(self.maximum) and self.value is not None

    def overall(self, scale=1000):
        done = min(self.value, self.maximum) / self.maximum if self.determinate else 0.0
        return int(round(scale * (self.index + done) / self.count))


class Stages:
    def __init__(self, callback, names):
        self._callback, self._names = callback, tuple(names)

    def start(self, name):
        """Report the start of stage `name`; returns its step callback `(value, maximum)` to
        hand to the engine, or None without a callback (the engine then reports nothing)."""
        if name not in self._names:
            raise ValueError(f"unknown stage {name!r}; expected one of {self._names}")
        if self._callback is None:
            return None
        index, count, callback = self._names.index(name), len(self._names), self._callback
        callback(ProgressEvent(name, index, count))
        return lambda value, maximum: callback(ProgressEvent(name, index, count, value, maximum))
