"""Photo -> Reduce noise: one layer in an "Atelier denoise" group on top (imaging.denoise).

- wavelet: Krita's wavelet noise reducer as a live filter layer (the strength is its threshold);
- ai: a 1x model (1xDeNoise RealPLKSR, CC BY 4.0) cleans a copy of the picture through ComfyUI,
  once; the strength is then its opacity, live.

The copy is taken without the plugin's marks, previews and its own denoise. Requires Krita and
PyQt5; import only from code running inside Krita.
"""
from krita import Selection
from PyQt5.QtCore import QByteArray

from ..comfyui import workflows as wf
from ..imaging import denoise as dn
from ..vision import detect
from ..workbench import nodes
from . import _krita, preview, progress

GROUP = "Atelier denoise"
NAMES = {"wavelet": "Noise reduction", "ai": "Denoised (AI)"}
STAGES = ("upload", "denoise", "layers")
_BUILT = {}  # document -> the Denoise its layer was made for


class ModelMissing(RuntimeError):
    ui_key = "error_denoise_model_missing"


def find_group(doc):
    return next((node for node in nodes.top_level(doc) if node.name() == GROUP), None)


def _picture(doc):
    group = find_group(doc)
    shown = group is not None and group.visible()
    if shown:
        group.setVisible(False)
    try:
        with preview.hidden(doc):
            return detect._canvas(doc)
    finally:
        if shown:
            group.setVisible(True)


def _new_group(doc):
    old = find_group(doc)
    group = nodes.add_group(doc, doc.rootNode(), GROUP, above=nodes.top_level(doc)[-1])
    group.setPassThroughMode(True)
    if old is not None:
        old.remove()
    return group


def apply(doc, d):
    """Show `d` (imaging.denoise.Denoise) with Krita's reducer, live; for the AI method only its
    strength (the AI layer must exist: `apply_ai`). Returns the shown layer's name."""
    group = find_group(doc)
    built = _BUILT.get(id(doc))
    if d.method == "ai":
        if group is None or built is None or built.method != "ai":
            raise ValueError("the AI denoise runs with apply_ai first")
    elif group is None or built is None or dn.rebuild(built, d):
        group = _new_group(doc)
        group.setVisible(False)
        whole = Selection()
        whole.select(0, 0, doc.width(), doc.height(), 255)
        spec = dn.layer(d)
        group.addChildNode(doc.createFilterLayer(
            NAMES["wavelet"], nodes.configured_filter(spec.filter, spec.properties), whole), None)
        group.setVisible(True)
    node = group.childNodes()[0]
    spec = dn.layer(d)
    if spec.filter is not None:
        node.setFilter(nodes.configured_filter(spec.filter, spec.properties))
    else:
        node.setOpacity(spec.opacity)
    node.setVisible(d.strength > 0)
    _BUILT[id(doc)] = d
    _krita.breathe()
    doc.refreshProjection()  # Krita does not redraw a filter layer whose filter changed
    return [node.name()] if d.strength > 0 else []


def apply_ai(doc, strength, engine=None, settings=None, on_progress=None):
    """The picture cleaned by the 1x AI model on "Denoised (AI)", at `strength` (its opacity)."""
    engine, settings = _krita.defaults(engine, settings)
    listing = getattr(engine, "upscalers", None)
    if listing is not None and dn.AI_MODEL not in listing():
        raise ModelMissing(f"{dn.AI_MODEL} is not in ComfyUI's upscale_models")
    stages = progress.Stages(on_progress, STAGES)
    stages.start("upload")
    picture = _picture(doc)
    with _krita.scratch() as folder:
        image = _krita.upload(engine, picture, folder, "denoise", "image")
    cleaned = _krita.run_image(engine, wf.restore_1x(image, dn.AI_MODEL), settings,
                               picture.width(), picture.height(), progress=stages.start("denoise"))
    stages.start("layers")
    group = _new_group(doc)
    node = nodes.new_paint_layer(doc, NAMES["ai"])
    node.setPixelData(QByteArray(nodes.bgra_bytes(cleaned)), 0, 0, cleaned.width(),
                      cleaned.height())
    group.addChildNode(node, None)
    _BUILT[id(doc)] = dn.Denoise("ai", strength)
    return apply(doc, dn.Denoise("ai", strength))


def remove(doc):
    """Take the noise reduction out; False when there was none."""
    group = find_group(doc)
    _BUILT.pop(id(doc), None)
    if group is None:
        return False
    group.remove()
    doc.refreshProjection()
    return True
