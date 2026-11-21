"""Generate from text (+ reference photos through IP-Adapter) into a new "Generated" layer.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from ..comfyui import workflows as wf
from ..prompting.enhancer import enhance
from . import _krita, jobs, plan, progress

LAYER_NAME = "Generated"


def generate(doc, prompt, style="photo", techniques=(), references=(), face_references=(),
             seed=None, engine=None, settings=None, enhanced=None, on_progress=None,
             analysis=None, interview=None, mood=""):
    """txt2img at the document size (multiples of 8; long side capped at plan.MAX_SIDE and
    scaled back up smoothly) added as a new top layer. references: paths, (path, weight) or
    jobs.ReferenceSpec (a role: general, style, composition, structure or palette, and an
    optional region mask of the document size).
    `enhanced` (an EnhancedPrompt, e.g. edited by the user) replaces automatic enhancement.
    `face_references` are cropped face photos (paths or (path, weight)) that keep an identity
    through the plus-face IP-Adapter. `mood` (English phrases) is added to the positive prompt.
    `on_progress` receives progress.ProgressEvent for each stage and sampler step."""
    stages = progress.Stages(on_progress, ("upload", "generate", "layers"))
    engine, settings = _krita.defaults(engine, settings)
    enhanced = enhanced or enhance(prompt, style, techniques)
    seed = jobs.resolve_seed(seed)
    width, height = doc.width(), doc.height()
    gen_w, gen_h = plan.generation_size(width, height)
    specs = jobs.normalize_reference_specs(references)
    faces = jobs.normalize_references(face_references, default_weight=0.75)

    stages.start("upload")
    with _krita.scratch() as folder:
        refs = _krita.reference_inputs(engine, specs, folder, "generate", gen_w, gen_h)
    uploaded_faces = [engine.upload(path, _krita.unique_name("generate", "face", path))
                      for path, _ in faces]
    enhanced = jobs.with_phrases(enhanced, refs.phrases + [mood])
    graph = wf.text_to_image(
        settings.sampler(seed), enhanced.positive, enhanced.negative, gen_w, gen_h,
        refs.adapters
        + [wf.Reference(name, w, face=True) for name, (_, w) in zip(uploaded_faces, faces)],
        guides=refs.guides)
    image = _krita.run_image(engine, graph, settings, width, height, progress=stages.start("generate"))

    stages.start("layers")
    layer = _krita.add_top_layer(doc, LAYER_NAME, image)
    recipe = jobs.build_recipe(
        "generate", prompt, enhanced, settings, seed,
        {"style": style, "techniques": [list(t) for t in techniques], "width": width,
         "height": height, "generation_width": gen_w, "generation_height": gen_h},
        refs.entries
        + [{"path": path, "weight": w, "uploaded": name, "face": True}
           for (path, w), name in zip(faces, uploaded_faces)],
        analysis=analysis, interview=interview)
    return _krita.finish(doc, layer, recipe, enhanced.warnings, settings)
