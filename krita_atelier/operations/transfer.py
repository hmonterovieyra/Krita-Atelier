"""Object Transfer: an object cut out of a reference document lands in the picture.

The object is a mask over the reference (its selection, or what Find found there); with
`refine` BiRefNet moves its edge to the reference photo's first. It is cut out of what the
reference shows and added to the picture as "Transferred object" (its transparency mask holds the
object's edge), scaled into the picture's box or set low in the middle (workbench.transfer), and
made the active layer: ready for Krita's transform tool and for Integrate > Mark the active
layer.
Neither document's existing layers change.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from dataclasses import replace

from PyQt5.QtGui import QImage

from ..workbench import mask_edges as me
from ..workbench import nodes
from ..workbench import transfer as tf
from ..workbench.compose import add_refine_layer
from . import _krita, background, jobs

OPERATION = "transfer_object"
LAYER = ("Transferred object", "Transferred object area")


class NoObject(ValueError):
    ui_key = "error_transfer_no_object"


def _object_bytes(source, mask):
    message = "there is no object: select it or find it in the reference first"
    if mask is None or mask.isNull():
        raise NoObject(message)
    width, height = source.width(), source.height()
    data = nodes.gray_bytes(_krita.scaled(mask, width, height)
                            .convertToFormat(QImage.Format_Grayscale8))
    if not data or max(data) < 128:
        raise NoObject(message)
    return data


def transfer(source, mask, target, refine=False, box=None, engine=None, settings=None,
             on_progress=None):
    """Cut the object (`mask`, a Grayscale8 mask over `source`) out of `source` and add it to
    `target` as "Transferred object", inside `box` (x, y, w, h in `target`) or low in the
    middle. Returns an OperationResult."""
    engine, settings = _krita.defaults(engine, settings)
    width, height = source.width(), source.height()
    data = _object_bytes(source, mask)
    if refine:
        data = background.refined(source, data, engine, settings, OPERATION)
    taken = me.crop_box(data, width, height, grow=0)
    if taken is None:
        raise NoObject("there is no object: select it or find it in the reference first")
    x, y, w, h = taken
    cut = b"".join(data[(y + row) * width + x:(y + row) * width + x + w] for row in range(h))
    pixels = background.visible_photo(source).copy(x, y, w, h)
    placed = tf.placement(w, h, target.width(), target.height(), box)
    px, py, pw, ph = placed
    patch = _krita.scaled(pixels, pw, ph)
    edge = _krita.scaled(nodes.gray_image(cut, w, h), pw, ph).convertToFormat(QImage.Format_Grayscale8)
    layer = add_refine_layer(target, patch, edge, x=px, y=py, name=LAYER[0], mask_name=LAYER[1])
    target.setActiveNode(layer)
    params = {"source": source.fileName() or source.name(), "taken": list(taken),
              "placed": list(placed), "refine": refine}
    if box is not None:
        params["box"] = list(box)
    recipe = jobs.build_recipe(OPERATION, "", None, settings, 0, params,
                               model="BiRefNet HR-matting" if refine else "-")
    if not refine:
        recipe = replace(recipe, checkpoint="")  # no model ran
    return _krita.finish(target, layer, recipe, [], settings)
