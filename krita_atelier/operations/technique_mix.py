"""Technique mixing: one generated layer per technique, mixed with Krita layer opacity.

The user picks several techniques with weights (e.g. 70 % oil impasto + 30 % watercolour) and,
optionally, a region mask per technique (background in watercolour, subject in oil). Each
technique is rendered from the same prompt with valid SDXL prompt weights, added as its own named
layer with an opacity that reproduces the requested proportions (`plan.layer_opacities`) and, when
given, a transparency mask that limits it to its region. User layers are never touched.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from dataclasses import dataclass, field

from .. import catalog
from ..comfyui import workflows as wf
from ..prompting.enhancer import enhance
from ..workbench import nodes
from . import _krita, jobs, plan, progress

LAYER_PREFIX = "Technique: "
MIX_OPERATION = "technique_mix"


@dataclass(frozen=True)
class Choice:
    technique: str  # catalog id: style, artist or "artist:facet"
    weight: float = 1.0
    region: str = ""  # key into `masks`; empty means the whole image


@dataclass
class MixResult:
    layers: list
    recipe: object
    recipe_path: object = None
    warnings: list = field(default_factory=list)


def layer_name(technique, lang="en"):
    return LAYER_PREFIX + catalog.load().get(technique).display_name(lang)


def clear_mix(doc):
    """Remove the technique layers created by `mix` (only those); False when there were none."""
    removed = False
    for node in doc.rootNode().childNodes():
        if node.type() == "paintlayer" and node.name().startswith(LAYER_PREFIX):
            node.remove()
            removed = True
    if removed:
        doc.refreshProjection()
    return removed


def _opacity(share):
    return int(share * 255 + 0.5)


def mix(doc, prompt, choices, masks=None, seed=None, engine=None, settings=None, references=(),
        on_progress=None, lang="en", analysis=None, interview=None):
    """Render each technique and stack the layers mixed at their weights; returns a MixResult.

    `masks` maps region names to document-sized grayscale images (from `vision.segment`)."""
    text = " ".join((prompt or "").split())
    if not text:
        raise ValueError("technique mixing needs a prompt")
    choices = list(choices)
    if not choices:
        raise ValueError("technique mixing needs at least one technique")
    names = [layer_name(choice.technique, lang) for choice in choices]  # unknown id: KeyError now
    opacities = plan.layer_opacities([choice.weight for choice in choices])
    masks = masks or {}
    for choice in choices:
        if choice.region and choice.region not in masks:
            raise KeyError(f"no mask for region {choice.region!r}")
        if choice.region:
            mask = masks[choice.region]
            if mask.width() != doc.width() or mask.height() != doc.height():
                raise ValueError(f"region mask must be {doc.width()}x{doc.height()}, "
                                 f"got {mask.width()}x{mask.height()}")
    engine, settings = _krita.defaults(engine, settings)
    seed = jobs.resolve_seed(seed)
    refs = jobs.normalize_references(references)
    width, height = doc.width(), doc.height()
    gen_w, gen_h = plan.generation_size(width, height)
    count = len(choices) + 1

    def report(stage, index, value=None, maximum=None):
        if on_progress is not None:
            on_progress(progress.ProgressEvent(stage, index, count, value, maximum))

    uploaded = [(engine.upload(path, _krita.unique_name("mix", "reference", path)), weight)
                for path, weight in refs]
    layers, per_choice = [], []
    for index, choice in enumerate(choices):
        report("generate", index)
        enhanced = enhance(text, "painting", [(choice.technique, 1.0)])
        # the same seed keeps the composition aligned between techniques, so blending does not ghost
        graph = wf.text_to_image(settings.sampler(seed), enhanced.positive, enhanced.negative,
                                 gen_w, gen_h, prefix="atelier_mix",
                                 references=[wf.Reference(name, weight) for name, weight in uploaded])
        steps = (lambda value, maximum, i=index: report("generate", i, value, maximum)
                 ) if on_progress is not None else None
        image = _krita.run_image(engine, graph, settings, width, height, progress=steps)
        layer = _krita.add_top_layer(doc, names[index], image)
        nodes.style(layer, opacity=_opacity(opacities[index]))
        if choice.region:
            nodes.add_transparency_mask(doc, layer, f"Region: {choice.region}", masks[choice.region])
        layers.append(layer)
        per_choice.append({"technique": choice.technique, "weight": choice.weight,
                           "region": choice.region, "opacity": opacities[index],
                           "positive": enhanced.positive, "negative": enhanced.negative,
                           "seed": seed})
    report("layers", len(choices))
    doc.refreshProjection()
    base = enhance(text, "painting", [])
    recipe = jobs.build_recipe(
        MIX_OPERATION, text, base, settings, seed,
        {"techniques": per_choice, "width": width, "height": height,
         "generation_width": gen_w, "generation_height": gen_h},
        [{"path": path, "weight": weight, "uploaded": name} for (name, weight), (path, _) in
         zip(uploaded, refs)], analysis=analysis, interview=interview)
    path, warnings = jobs.save_recipe(recipe, doc.fileName())
    return MixResult(layers=layers, recipe=recipe, recipe_path=path, warnings=list(warnings))
