"""Headless check (run with scripts/krita-headless.sh): "Save everything" writes one PNG per layer
the plugin painted and the final image, with automatic names, and never overwrites a file."""
import json
import os
import traceback

from operations_fake import new_document


def _image(w, h, rgba):
    from PyQt5.QtGui import QColor, QImage
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor(*rgba))
    return img


def build(out_dir):
    from PyQt5.QtGui import QImage
    from krita_atelier import export_names
    from krita_atelier.operations import (add_object, cleanup, details, expand_canvas, export,
                                          face_swap, generate, integrate, klein_edit, modify_area,
                                          landscape, portrait, remove_object, replace_object, smooth,
                                          technique_mix, upscale)
    from krita_atelier.workbench import compose, nodes
    res = {"ok": True}
    # the pure module's list must be exactly what the operations name their image layers (every
    # operation: Clean up, Smooth, Integrate and Klein were missing and were not saved)
    names = {generate.LAYER_NAME, remove_object.LAYER_NAME, replace_object.LAYER_NAME,
             modify_area.LAYER_NAME, expand_canvas.LAYER_NAME, add_object.GROUP_NAME,
             compose.REFINE_LAYER, upscale.LAYER_NAME, face_swap.LAYER_NAME,
             face_swap.TONE_LAYER, face_swap.TEXTURE_LAYER, *details.LAYER_NAMES.values(),
             cleanup.LAYER[0], smooth.LAYER[0], integrate.COLOUR_LAYER[0],
             integrate.OBJECT_LAYER[0], klein_edit.LAYER_NAME, portrait.RETOUCHED,
             landscape.RETOUCHED,
             *(layer for layer, _area in klein_edit.MARKED_LAYERS.values())}
    res["layer_names"] = {"missing": sorted(names - set(export_names.GENERATED_LAYERS)),
                          "extra": sorted(set(export_names.GENERATED_LAYERS) - names)}
    res["prefix"] = technique_mix.LAYER_PREFIX == export_names.TECHNIQUE_PREFIX

    doc = new_document("Mi perro", 80, 60)
    root = doc.rootNode()
    nodes.add_paint_layer(doc, root, "Generated", _image(80, 60, (200, 0, 0, 255)))
    warhol = nodes.add_paint_layer(doc, root, "Technique: Andy Warhol", _image(80, 60, (0, 200, 0, 255)))
    hidden = nodes.add_paint_layer(doc, root, "Technique: Vincent van Gogh — Saint-Rémy period",
                                   _image(80, 60, (0, 0, 200, 255)))
    hidden.setVisible(False)
    nodes.add_paint_layer(doc, root, "Atelier mark: remove", _image(80, 60, (255, 0, 255, 255)))
    nodes.add_paint_layer(doc, root, "My own layer", _image(80, 60, (9, 9, 9, 40)))
    nodes.add_paint_layer(doc, root, "Atelier preview", _image(80, 60, (230, 0, 230, 255)))
    doc.refreshProjection()
    folder = os.path.join(out_dir, "saved")
    written = export.export_all(doc, folder)
    res["files"] = [os.path.basename(p) for p in written]
    shot = QImage(os.path.join(folder, "mi-perro_02_andy-warhol.png"))
    res["layer_png"] = [shot.width(), shot.height(), shot.pixelColor(10, 10).green()]
    final = QImage(str(written[-1]))
    res["final_pixel"] = [final.pixelColor(10, 10).red(), final.pixelColor(10, 10).green(),
                          final.pixelColor(10, 10).blue()]
    res["mark_visible_after"] = next(n for n in root.childNodes()
                                     if n.name() == "Atelier mark: remove").visible()
    res["again"] = [os.path.basename(p) for p in export.export_all(doc, folder)][:1]
    res["without_final"] = len(export.export_all(doc, os.path.join(out_dir, "nofinal"),
                                                 include_final=False))
    # the newer layers, and generated layers inside groups (Klein techniques below 100 %); the
    # adjustment groups (Develop, Portrait) are part of the final image only
    newer = new_document("Calle", 40, 30)
    nroot = newer.rootNode()
    for name in ("Cleaned", "Smoothed", "Integrated object", "Edited · foto bar", "AI refine"):
        nodes.add_paint_layer(newer, nroot, name, _image(40, 30, (10, 10, 10, 255)))
    klein_group = nodes.add_group(newer, nroot, "Klein techniques")
    nodes.add_paint_layer(newer, klein_group, "Technique: Claude Monet", _image(40, 30, (0, 0, 9, 255)))
    develop = nodes.add_group(newer, nroot, "Atelier develop")
    nodes.add_filter_layer(newer, "Shadows", "levels", {"gammavalue": 1.2})
    res["newer"] = [os.path.basename(p) for p in export.export_all(newer, os.path.join(out_dir, "n"))]
    res["develop_children"] = len(develop.childNodes())
    newer.close()
    empty = new_document("Empty", 20, 20)
    res["nothing"] = [os.path.basename(p) for p in export.export_all(empty, os.path.join(out_dir, "e"))]
    empty.close()
    doc.close()
    return res


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build(os.environ["ATELIER_OUT_DIR"])
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out, "w") as f:
        json.dump(result, f, default=str)
