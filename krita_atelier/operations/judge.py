"""The quality judge: rank variants of one edit by the plugin's ComfyUI node's measures
(identity of the face, seam at the region's edge, drift outside it) and
workbench.judge.score. Local only. Requires PyQt5."""
import json

from ..comfyui import workflows as wf
from ..workbench import judge as scoring
from . import _krita

MISSING = "the quality judge is not installed in ComfyUI: the variants are in seed order"


def ready(engine):
    has_node = getattr(engine, "has_node", None)
    return has_node is not None and has_node(wf.JUDGE_NODE)


def rank(engine, settings, original, variants, mask, operation):
    """[(variant index, score)] best first for `variants` (QImages the size of `original`, the
    edited crop) within `mask` (a grey QImage, white is the region); None when the judge is not
    installed."""
    if not ready(engine):
        return None
    with _krita.scratch() as folder:
        base = _krita.upload(engine, original, folder, operation, "judge_original")
        names = [_krita.upload(engine, image, folder, operation, f"judge_variant_{i}")
                 for i, image in enumerate(variants, 1)]
        region = _krita.upload(engine, mask, folder, operation, "judge_mask")
    texts = engine.run_text(wf.judge(base, names, region), "measures", timeout=settings.timeout)
    measures = json.loads(texts[0])
    if len(measures) != len(variants):
        raise RuntimeError(f"the judge measured {len(measures)} of {len(variants)} variants")
    return scoring.rank(measures)
