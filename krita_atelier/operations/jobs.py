"""Pure job plumbing for the Krita operations: settings, seeds, the engine port, recipes, results.

The engine port is anything with `upload(path, name)`, `run(graph, timeout)` returning image
dicts (optionally `run(graph, timeout, progress=callback)` reporting sampler steps) and `download(image)` returning PNG bytes: `comfyui.client.ComfyClient`, or a fake in tests.
"""
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..comfyui.client import ComfyError
from ..comfyui.workflows import Sampler
from ..recipes.recipe import Recipe

DEFAULT_CHECKPOINT = "RealVisXL_V5.0_fp16.safetensors"
NO_FILE_WARNING = "document_not_saved"  # the document has no file name: recipe not written
DEFAULT_REFERENCE_WEIGHT = 0.6


@dataclass
class OperationSettings:
    checkpoint: str = DEFAULT_CHECKPOINT
    steps: int = 30
    cfg: float = 5.0
    sampler_name: str = "dpmpp_2m"
    scheduler: str = "karras"
    timeout: int = 600

    def sampler(self, seed):
        return Sampler(self.checkpoint, seed=seed, steps=self.steps, cfg=self.cfg,
                       sampler_name=self.sampler_name, scheduler=self.scheduler)


@dataclass
class OperationResult:
    layer: Any  # the new Krita node on top of the stack
    recipe: Recipe
    recipe_path: Any = None  # pathlib.Path, or None when the document has no file name
    warnings: list = field(default_factory=list)


def resolve_seed(seed):
    return random.randrange(2 ** 31) if seed is None else int(seed)


def normalize_references(references, default_weight=DEFAULT_REFERENCE_WEIGHT):
    """Reference photos as (path, weight): accepts plain paths or (path, weight) pairs."""
    out = []
    for ref in references or ():
        if isinstance(ref, (tuple, list)):
            out.append((str(ref[0]), float(ref[1])))
        else:
            out.append((str(ref), default_weight))
    return out


def run_single(engine, graph, timeout, progress=None):
    """Run a graph and return the PNG bytes of its first image. `progress(value, maximum)` is
    passed to the engine only when given, so engines without progress support keep working."""
    return run_all(engine, graph, timeout, progress)[0]


def run_all(engine, graph, timeout, progress=None):
    """Run a graph and return the PNG bytes of every image it saved, in order."""
    if progress is None:
        images = engine.run(graph, timeout=timeout)
    else:
        images = engine.run(graph, timeout=timeout, progress=progress)
    if not images:
        raise ComfyError("ComfyUI finished without returning an image")
    return [engine.download(image) for image in images]


def build_recipe(operation, user_prompt, enhanced, settings, seed, params, references=None, model=None,
                 analysis=None, interview=None):
    """Recipe for one job; `model` replaces the checkpoint for jobs without a sampler (upscale).
    `analysis` is the reference analysis list and `interview` the answers section (Phase 2)."""
    all_params = dict(params)
    if model is None:
        all_params.update(steps=settings.steps, cfg=settings.cfg, sampler=settings.sampler_name,
                          scheduler=settings.scheduler)
    return Recipe(
        operation=operation, user_prompt=user_prompt,
        positive=enhanced.positive if enhanced else "", negative=enhanced.negative if enhanced else "",
        checkpoint=model or settings.checkpoint, seed=seed, params=all_params,
        references=list(references or []), analysis=list(analysis or []),
        interview=dict(interview or {}),
    )


def save_recipe(recipe, document_path):
    """Save next to the document; without a file name return (None, [NO_FILE_WARNING])."""
    if not document_path:
        return None, [NO_FILE_WARNING]
    return recipe.save_next_to(Path(document_path)), []
