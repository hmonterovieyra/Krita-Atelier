""""Save everything": one PNG per layer the plugin painted and the final image, named by
`export_names` from the document, the painters and the styles.

Every generated layer is saved, hidden alternatives and those inside groups included, at the
document size with its transparency; the user's own layers, the marks and the adjustments
(finishing, Develop, Portrait) are not saved alone
(the finishing is part of the final image). The final image is what the canvas shows, with the
marks hidden while it is read. Nothing is overwritten.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from pathlib import Path

from PyQt5.QtGui import QImage

from .. import export_names
from . import mark, preview


def generated_layers(doc):
    """The layers the plugin painted, bottom to top: at the top level and inside groups that are
    not images themselves (Klein techniques below 100 %); a generated group ("Added object") is
    one image. Adjustment groups (Develop, Portrait) hold no image: they are in the final one."""
    def walk(parent):
        found = []
        for node in parent.childNodes():
            if export_names.is_generated(node.name()):
                found.append(node)
            elif node.type() == "grouplayer":
                found.extend(walk(node))
        return found
    return walk(doc.rootNode())


def _save(image, folder, file_name):
    path = export_names.unique_path(folder, file_name)
    if not image.save(str(path), "PNG"):
        raise OSError(f"could not write {path}")
    return path


def _layer_image(node, width, height):
    data = bytes(node.projectionPixelData(0, 0, width, height))
    return QImage(data, width, height, width * 4, QImage.Format_ARGB32).copy()  # own the pixels


def _final_image(doc, width, height):
    shown = [node for node in mark.marks(doc) if node.visible()]
    for node in shown:
        node.setVisible(False)
    try:
        doc.refreshProjection()
        doc.waitForDone()
        return doc.projection(0, 0, width, height)
    finally:
        for node in shown:
            node.setVisible(True)
        if shown:
            doc.refreshProjection()


def export_all(doc, folder, include_final=True):
    """Write the generated layers (and the final image) into `folder`; returns the paths."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    width, height = doc.width(), doc.height()
    layers = generated_layers(doc)
    plan = export_names.plan_export(doc.fileName() or doc.name(), [n.name() for n in layers],
                                    visible=[n.name() for n in layers if n.visible()])
    written = [_save(_layer_image(node, width, height), folder, file_name)
               for node, (_, file_name) in zip(layers, plan.layers)]
    if include_final:
        with preview.hidden(doc):
            final = _final_image(doc, width, height)
        written.append(_save(final, folder, plan.final))
    return written


RECIPES_FOLDER = "recipes"


def export_recipes(doc, folder):
    """Copy the document's recipes (`<document>.atelier/*.json`) into `folder/recipes`; returns
    the written paths ([] when it has none)."""
    import shutil
    source = export_names.recipe_folder(doc.fileName())
    files = sorted(source.glob("*.json")) if source is not None and source.is_dir() else []
    if not files:
        return []
    target = Path(folder) / RECIPES_FOLDER
    target.mkdir(parents=True, exist_ok=True)
    return [Path(shutil.copy2(path, export_names.unique_path(target, path.name))) for path in files]
