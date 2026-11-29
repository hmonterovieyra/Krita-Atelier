"""Krita/PyQt5 glue shared by the operations: projection export, engine image transfer,
selection masks, stacking new layers on top and recipe saving.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
import os
import shutil
import tempfile
import time
import uuid
from contextlib import contextmanager

from krita import Selection
from PyQt5.QtCore import QByteArray, QCoreApplication, QEventLoop, Qt
from PyQt5.QtGui import QImage

from ..comfyui.client import ComfyClient, ComfyError
from ..prompting import palette
from ..workbench import nodes
from . import jobs


def defaults(engine, settings):
    return engine or ComfyClient(), settings or jobs.OperationSettings()


# Past about 5 s without handling its events the desktop says Krita is not responding (measured:
# Portrait's Apply held it 9.2 s on a 4225 px photo). Pure work goes off the GUI thread
# (off_gui); Krita calls must stay on it and breathe between steps.
BREATH_S = 0.25
_BREATH = [0.0]  # when Krita last handled its events here


def off_gui(engine, fn, *args):
    """fn(*args) on the job's worker thread when the engine has one (the panel's), else here.
    Only for pure work: no Krita API call may run off the GUI thread."""
    offload = getattr(engine, "offload", None)
    return offload(fn, *args) if offload is not None else fn(*args)


def breathe():
    """Let Krita handle its pending events (repaints, the desktop's are-you-alive ping) during
    long work on the GUI thread, at most every BREATH_S; clicks and keys wait, so nothing starts
    a second change meanwhile."""
    now = time.monotonic()
    if now - _BREATH[0] < BREATH_S:
        return
    _BREATH[0] = now
    app = QCoreApplication.instance()
    if app is not None:
        app.processEvents(QEventLoop.ExcludeUserInputEvents)


def projection(doc):
    """The flattened document as an ARGB32 QImage (what the user sees)."""
    doc.refreshProjection()
    doc.waitForDone()
    return doc.projection(0, 0, doc.width(), doc.height()).convertToFormat(QImage.Format_ARGB32)


@contextmanager
def scratch():
    path = tempfile.mkdtemp(prefix="atelier-op-")
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def unique_name(operation, role, source=None):
    ext = os.path.splitext(str(source))[1].lower() if source else ".png"
    return f"atelier_{operation}_{uuid.uuid4().hex[:10]}_{role}{ext or '.png'}"


def upload(engine, image, folder, operation, role):
    """Save a QImage as PNG and upload it under a unique name; returns the engine's name."""
    name = unique_name(operation, role)
    path = os.path.join(folder, name)
    if not off_gui(engine, image.save, path, "PNG"):  # 2.6 s for a 8 MP photo
        raise IOError(f"could not write {path}")
    return engine.upload(path, name)


def run_image(engine, graph, settings, width=None, height=None, progress=None):
    """Run a graph and return its first image, smoothly scaled to width x height if given."""
    data = jobs.run_single(engine, graph, settings.timeout, progress)

    def decoded():
        img = QImage.fromData(data, "PNG")
        if not img.isNull() and width and (img.width(), img.height()) != (width, height):
            img = img.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        return img
    img = off_gui(engine, decoded)
    if img.isNull():
        raise ComfyError("ComfyUI returned an image Krita cannot read")
    return img


def scaled(image, width, height):
    return image.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def softened_mask(selection, rect, grow, feather):
    """Mask of `rect` (x, y, w, h) from a copy of the selection, grown and feathered with
    Krita's selection tools."""
    sel = selection.duplicate()
    if grow:
        sel.grow(grow, grow)
    if feather:
        sel.feather(feather)
    x, y, w, h = rect
    return nodes.gray_image(sel.pixelData(x, y, w, h), w, h)


def selection_from_alpha(image, x, y):
    """Krita selection from a QImage's alpha channel placed at (x, y)."""
    alpha = nodes._packed(image.convertToFormat(QImage.Format_Alpha8), 1)
    sel = Selection()
    sel.setPixelData(QByteArray(alpha), x, y, image.width(), image.height())
    return sel


def palette_colors(path, count=5):
    """Dominant (r, g, b) colours of an image file, read at 64x64."""
    img = QImage(str(path))
    if img.isNull():
        raise IOError(f"could not read the image {path}")
    raw = nodes._packed(scaled(img, 64, 64).convertToFormat(QImage.Format_RGBA8888), 4)
    return palette.dominant_colors([tuple(raw[i:i + 4]) for i in range(0, len(raw), 4)], count)


def reference_inputs(engine, specs, folder, operation, width, height):
    """jobs.reference_inputs with Krita's uploads: photos under the operation's reference name,
    region masks scaled to the generation size."""
    return jobs.reference_inputs(
        specs, lambda path: engine.upload(path, unique_name(operation, "reference", path)),
        lambda mask: upload(engine, engine_mask(scaled(mask, width, height)), folder, operation,
                            "region"),
        palette_colors)


def engine_mask(mask):
    """Masks go to ComfyUI as RGB PNGs (LoadImageMask reads the red channel)."""
    return mask.convertToFormat(QImage.Format_RGB32)


def add_top_layer(doc, name, image, x=0, y=0):
    root = doc.rootNode()
    existing = root.childNodes()
    return nodes.add_paint_layer(doc, root, name, image, x, y, above=existing[-1] if existing else None)


def finish(doc, layer, recipe, warnings, settings=None):
    """Refresh the canvas and save the recipe (unless `settings.save_recipes` is off)."""
    doc.refreshProjection()
    path, save_warnings = jobs.save_recipe(recipe, doc.fileName(), settings)
    return jobs.OperationResult(layer=layer, recipe=recipe, recipe_path=path,
                                warnings=list(warnings) + save_warnings)
