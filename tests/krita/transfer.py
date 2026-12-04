"""Headless check: Object Transfer cuts an object out of a reference document (its mask) and puts
it in the picture on its own layer, scaled into the picture's box or low in the middle; Integrate
can then take that layer. The reference and the picture are never changed."""
import hashlib
import json
import os
import traceback

from background import WHITE, MatteEngine, photo_document, subject_mask
from operations_fake import FakeEngine, tree

TW, TH = 300, 200


def picture(name):
    from krita import Krita
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.workbench import nodes
    doc = Krita.instance().createDocument(TW, TH, name, "RGBA", "U8", "", 72.0)
    for node in doc.rootNode().childNodes():
        node.remove()
    image = QImage(TW, TH, QImage.Format_ARGB32)
    image.fill(QColor(30, 120, 60))
    nodes.add_paint_layer(doc, doc.rootNode(), "Picture", image)
    return doc


def digest(doc, name):
    node = doc.nodeByName(name)
    return hashlib.sha1(bytes(node.pixelData(0, 0, doc.width(), doc.height()))).hexdigest()


def seen(doc, x, y):
    from krita_atelier.operations import _krita
    colour = _krita.projection(doc).pixelColor(x, y)
    return [colour.red(), colour.green(), colour.blue(), colour.alpha()]


def failure(fn):
    try:
        fn()
        return None
    except Exception as exc:  # noqa: BLE001 - the message is the observed effect
        return f"{type(exc).__name__}: {exc}"


def build():
    from PyQt5.QtGui import QColor, QImage
    from krita_atelier.operations import integrate, transfer
    from krita_atelier.operations.jobs import OperationSettings
    settings = OperationSettings(save_recipes=False)
    out = {"ok": True}
    source = photo_document("reference")  # a white 80 x 70 object at (60, 30) on grey
    source_before = digest(source, "Photo")
    target = picture("picture")
    target_before = digest(target, "Picture")

    result = transfer.transfer(source, subject_mask(), target, engine=FakeEngine(),
                               settings=settings)
    layer = result.layer
    bounds = layer.bounds()
    out["plain"] = {"tree": [[n["name"], [c["name"] for c in n["children"]]]
                             for n in tree(target.rootNode())],
                    "bounds": [bounds.x(), bounds.y(), bounds.width(), bounds.height()],
                    "inside": seen(target, 150, 140), "outside": seen(target, 5, 5),
                    "active": target.activeNode().name() if target.activeNode() else None,
                    "operation": result.recipe.operation, "params": result.recipe.params,
                    "model": result.recipe.checkpoint,
                    "source_kept": digest(source, "Photo") == source_before,
                    "target_kept": digest(target, "Picture") == target_before}
    mark = integrate.mark_from_layer(target, layer)  # Integrate > Mark the active layer takes it
    out["integrate_mark"] = mark.name() if mark is not None else None
    layer.remove()

    result = transfer.transfer(source, subject_mask(), target, box=(10, 20, 100, 60),
                               engine=FakeEngine(), settings=settings)
    out["box"] = {"placed": result.recipe.params["placed"], "inside": seen(target, 60, 79)}
    result.layer.remove()

    empty = QImage(source.width(), source.height(), QImage.Format_Grayscale8)
    empty.fill(QColor(0, 0, 0))
    out["no_object"] = failure(lambda: transfer.transfer(source, empty, target,
                                                         engine=FakeEngine(), settings=settings))

    result = transfer.transfer(source, subject_mask(top_short=2), target, refine=True,
                               engine=MatteEngine(), settings=settings)
    out["refined"] = {"model": result.recipe.checkpoint, "refine": result.recipe.params["refine"],
                      "taken": result.recipe.params["taken"]}
    out["white"] = list(WHITE)
    source.close()
    target.close()
    return out


def __main__(args):
    out_path = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.json")
    try:
        result = build()
    except Exception:
        result = {"ok": False, "error": traceback.format_exc()}
    with open(out_path, "w") as f:
        json.dump(result, f, default=str)
