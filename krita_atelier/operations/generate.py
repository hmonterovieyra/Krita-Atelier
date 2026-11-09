"""Generate from text (+ reference photos through IP-Adapter) into a new "Generated" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..comfyui import workflows as wf
from ..prompting.enhancer import enhance
from . import _krita, jobs, plan, progress

LAYER_NAME = "Generated"


def generate(doc, prompt, style="photo", techniques=(), references=(), face_references=(),
             seed=None, engine=None, settings=None, enhanced=None, on_progress=None,
             analysis=None, interview=None):
    """txt2img at the document size (multiples of 8; long side capped at plan.MAX_SIDE and
    scaled back up smoothly) added as a new top layer. references: paths or (path, weight).
    `enhanced` (an EnhancedPrompt, e.g. edited by the user) replaces automatic enhancement.
    `face_references` are cropped face photos (paths or (path, weight)) that keep an identity
    through the plus-face IP-Adapter. `on_progress` receives progress.ProgressEvent for each stage
    and sampler step."""
    stages = progress.Stages(on_progress, ("upload", "generate", "layers"))
    engine, settings = _krita.defaults(engine, settings)
    enhanced = enhanced or enhance(prompt, style, techniques)
    seed = jobs.resolve_seed(seed)
    width, height = doc.width(), doc.height()
    gen_w, gen_h = plan.generation_size(width, height)
    refs = jobs.normalize_references(references)
    faces = jobs.normalize_references(face_references, default_weight=0.75)

    stages.start("upload")
    uploaded = [engine.upload(path, _krita.unique_name("generate", "reference", path)) for path, _ in refs]
    uploaded_faces = [engine.upload(path, _krita.unique_name("generate", "face", path))
                      for path, _ in faces]
    graph = wf.text_to_image(
        settings.sampler(seed), enhanced.positive, enhanced.negative, gen_w, gen_h,
        [wf.Reference(name, w) for name, (_, w) in zip(uploaded, refs)]
        + [wf.Reference(name, w, face=True) for name, (_, w) in zip(uploaded_faces, faces)])
    image = _krita.run_image(engine, graph, settings, width, height, progress=stages.start("generate"))

    stages.start("layers")
    layer = _krita.add_top_layer(doc, LAYER_NAME, image)
    recipe = jobs.build_recipe(
        "generate", prompt, enhanced, settings, seed,
        {"style": style, "techniques": [list(t) for t in techniques], "width": width,
         "height": height, "generation_width": gen_w, "generation_height": gen_h},
        [{"path": path, "weight": w, "uploaded": name} for (path, w), name in zip(refs, uploaded)]
        + [{"path": path, "weight": w, "uploaded": name, "face": True}
           for (path, w), name in zip(faces, uploaded_faces)],
        analysis=analysis, interview=interview)
    return _krita.finish(doc, layer, recipe, enhanced.warnings)
