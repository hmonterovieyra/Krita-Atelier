"""Technique thumbnails rendered locally for the user's own subject and cached on disk.

Pure Python (no Krita or PyQt5): the docker uploads any reference photos and passes their ComfyUI
names, this module builds the SDXL graph, runs it and stores the PNG outside the document in
`~/.cache/krita-atelier/thumbnails/`. The cache key covers everything that changes the image, so a
second visit to the technique menu costs nothing.
"""
import hashlib
import os
from pathlib import Path

from .comfyui import workflows as wf
from .operations import jobs
from .prompting.enhancer import enhance

DEFAULT_SIZE = 384
DEFAULT_STEPS = 12
SEED = 7  # fixed: the same subject and technique always give the same thumbnail
CACHE_DIR = Path(os.environ.get("ATELIER_CACHE", Path.home() / ".cache" / "krita-atelier")) / "thumbnails"


def cache_key(subject, technique, checkpoint, steps, size, references=()):
    """Stable hash of everything that changes the rendered thumbnail."""
    parts = [subject.strip(), technique, checkpoint, str(steps), str(size)]
    parts += [f"{path}:{weight}" for path, weight in references]
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def _path(cache_dir, key, technique):
    safe = "".join(char if char.isalnum() or char in "-_" else "_" for char in technique)[:40]
    return Path(cache_dir) / f"{key}-{safe}.png"


def thumbnail(subject, technique, engine, settings=None, size=DEFAULT_SIZE, steps=DEFAULT_STEPS,
              cache_dir=None, references=(), on_progress=None):
    """Local example of `technique` for `subject`; returns the cached PNG path.

    `references` are (ComfyUI image name, weight) pairs the caller already uploaded."""
    settings = settings or jobs.OperationSettings()
    subject = " ".join((subject or "").split())
    if not subject:
        raise ValueError("the technique menu needs a subject to render")
    cache_dir = Path(cache_dir or CACHE_DIR)
    key = cache_key(subject, technique, settings.checkpoint, steps, size, references)
    path = _path(cache_dir, key, technique)
    if path.exists():
        return path
    enhanced = enhance(subject, "painting", [(technique, 1.0)])
    sampler = wf.Sampler(settings.checkpoint, seed=SEED, steps=steps, cfg=settings.cfg,
                         sampler_name=settings.sampler_name, scheduler=settings.scheduler)
    graph = wf.text_to_image(sampler, enhanced.positive, enhanced.negative, size, size,
                             references=[wf.Reference(name, weight) for name, weight in references],
                             prefix="atelier_thumb")
    data = jobs.run_single(engine, graph, settings.timeout)
    cache_dir.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    partial.write_bytes(data)
    partial.replace(path)  # never leave a half-written thumbnail in the cache
    return path


def techniques(subject, technique_ids, engine, settings=None, size=DEFAULT_SIZE,
               steps=DEFAULT_STEPS, cache_dir=None, references=(), on_progress=None):
    """One thumbnail per technique id, in order; `on_progress(done, total)` after each one."""
    total = len(list(technique_ids))
    out = {}
    for done, technique in enumerate(technique_ids, start=1):
        out[technique] = thumbnail(subject, technique, engine, settings=settings, size=size,
                                   steps=steps, cache_dir=cache_dir, references=references)
        if on_progress is not None:
            on_progress(done, total)
    return out
