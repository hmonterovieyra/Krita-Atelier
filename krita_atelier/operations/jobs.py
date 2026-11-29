"""Pure job plumbing for the Krita operations: settings, seeds, the engine port, recipes, results.

The engine port is anything with `upload(path, name)`, `run(graph, timeout)` returning image
dicts (optionally `run(graph, timeout, progress=callback)` reporting sampler steps) and `download(image)` returning PNG bytes: `comfyui.client.ComfyClient`, or a fake in tests.
"""
import random
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, NamedTuple

from .. import export_names
from ..comfyui.client import ComfyError
from ..comfyui.workflows import DepthGuide, Reference, Sampler
from ..prompting import palette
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
    save_recipes: bool = True  # write a recipe next to the document after each job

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


ROLES = ("general", "style", "composition", "structure", "palette")
ADAPTER_ROLES = ("general", "style", "composition")  # the roles IP-Adapter carries
_ADAPTER_WEIGHT_TYPES = {"general": "", "style": "style transfer", "composition": "composition"}


class ReferenceSpec(NamedTuple):
    """A reference photo with what it lends: `role` is one of ROLES and `region` an optional
    document-sized mask (QImage) where an IP-Adapter role acts. A general reference without a
    region is today's plain (path, weight) reference."""
    path: str
    weight: float
    role: str = "general"
    region: Any = None


def normalize_reference_specs(references, default_weight=DEFAULT_REFERENCE_WEIGHT):
    """ReferenceSpec for each reference: plain paths, (path, weight) pairs or ReferenceSpec."""
    out = []
    for ref in references or ():
        if isinstance(ref, ReferenceSpec):
            if ref.role not in ROLES:
                raise ValueError(f"unknown reference role {ref.role!r}; expected one of {ROLES}")
            out.append(ref._replace(path=str(ref.path), weight=float(ref.weight)))
        else:
            path, weight = normalize_references([ref], default_weight)[0]
            out.append(ReferenceSpec(path, weight))
    return out


def adapter_weight_type(role):
    """The IPAdapterAdvanced weight type of an IP-Adapter role ("" keeps the default)."""
    return _ADAPTER_WEIGHT_TYPES[role]


def reference_entry(spec, uploaded):
    """The recipe entry of a reference; a general one without region keeps today's three keys."""
    entry = {"path": spec.path, "weight": spec.weight, "uploaded": uploaded}
    if spec.role != "general":
        entry["role"] = spec.role
    if spec.region is not None and spec.role in ADAPTER_ROLES:  # elsewhere a region does nothing
        entry["region"] = True
    return entry


@dataclass
class ReferenceInputs:
    adapters: list  # workflows.Reference, for IP-Adapter
    guides: list  # workflows.DepthGuide
    phrases: list  # prompt phrases (colour palettes)
    entries: list  # recipe entries, in the order of the references


def reference_inputs(specs, upload, upload_region, palette_of):
    """Split ReferenceSpec by role. `upload(path)` returns the engine's name of a photo,
    `upload_region(mask)` the name of an uploaded region mask, `palette_of(path)` the dominant
    (r, g, b) colours of a photo. A palette photo is never uploaded; a region only shapes an
    IP-Adapter role."""
    out = ReferenceInputs([], [], [], [])
    for spec in specs:
        name = None
        if spec.role == "palette":
            out.phrases.append(palette.palette_phrase(palette_of(spec.path), spec.weight))
        elif spec.role != "structure" or spec.weight > 0:  # a zero-strength depth guide is unused
            name = upload(spec.path)
        if spec.role in ADAPTER_ROLES:
            mask = upload_region(spec.region) if spec.region is not None else None
            out.adapters.append(Reference(name, spec.weight, mask=mask,
                                          weight_type=adapter_weight_type(spec.role)))
        elif spec.role == "structure" and spec.weight > 0:
            out.guides.append(DepthGuide(name, strength=spec.weight))
        out.entries.append(reference_entry(spec, name))
    out.phrases = [phrase for phrase in out.phrases if phrase]
    return out


def with_phrases(enhanced, phrases):
    """`enhanced` with the non-empty phrases added to its positive prompt; itself when none."""
    phrases = [p for p in phrases if p and p.strip()]
    if not phrases:
        return enhanced
    return replace(enhanced, positive=palette.with_phrases(enhanced.positive, phrases))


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


def save_recipe(recipe, document_path, settings=None):
    """Save in the document's recipes folder (export_names.recipe_folder, in the Pictures
    folder, never next to the photo); without a file name return (None, [NO_FILE_WARNING]).
    With `settings.save_recipes` off nothing is written and nothing is warned: (None, [])."""
    if settings is not None and not getattr(settings, "save_recipes", True):
        return None, []
    if not document_path:
        return None, [NO_FILE_WARNING]
    return recipe.save_in(export_names.recipe_folder(document_path,
                                                     export_names.pictures_dir())), []
