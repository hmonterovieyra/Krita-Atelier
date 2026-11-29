"""Develop the photo: the tone controls of imaging.tone as live Krita filter layers.

The layers live in one pass-through group ("Atelier develop"), so they act on every layer below
it and stay editable: the user can hide one, change its filter or its opacity. Shadows and
Highlights carry a graded selection made from a blurred luminance of the picture, so they reach
only the dark or the bright areas. The group is built once with all six layers; moving a
control afterwards only changes a filter (live: rebuilding read the areas again, 10 s on a
12-megapixel 16-bit photo, a filter change only re-renders).

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from contextlib import contextmanager

from krita import Selection
from PyQt5.QtCore import QByteArray, Qt

from ..imaging import tone
from ..workbench import nodes
from . import _krita, mark, plan

GROUP = "Atelier develop"
NAMES = {"brightness_contrast": "Brightness and contrast", "shadows": "Shadows",
         "highlights": "Highlights", "local_contrast": "Local contrast", "detail": "Detail",
         "vibrance": "Vibrance"}
THUMBNAIL = 256  # long side read by Automatic
AREA_BLUR = 96  # long side the luminance shrinks to before it grows back: soft dark/bright areas


def find_group(doc):
    return next((node for node in nodes.top_level(doc) if node.name() == GROUP), None)


@contextmanager
def _undeveloped(doc):
    """The picture as it is without the develop group and the marks."""
    hidden = [node for node in mark.marks(doc) + [find_group(doc)] if node and node.visible()]
    for node in hidden:
        node.setVisible(False)
    try:
        yield _krita.projection(doc)
    finally:
        for node in hidden:
            node.setVisible(True)
        if hidden:
            doc.refreshProjection()


def analyze(doc):
    """The automatic controls for the picture (imaging.tone.auto on a thumbnail)."""
    with _undeveloped(doc) as image:
        small = image.scaled(THUMBNAIL, THUMBNAIL, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return tone.auto(nodes.bgra_bytes(small))


def _selection(data, width, height):
    sel = Selection()
    sel.setPixelData(QByteArray(data), 0, 0, width, height)
    return sel


def _area_selection(image, area, zone=None):
    """Graded selection of the dark or bright areas of `image`, inside `zone` when given."""
    w, h = image.width(), image.height()
    small = image.scaled(AREA_BLUR, AREA_BLUR, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    blurred = small.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    data = tone.area_mask(nodes.gray_bytes(blurred), area)
    return _selection(plan.intersect_masks(data, zone) if zone is not None else data, w, h)


def _whole(doc, zone=None):
    """The whole picture, or only `zone` (document-sized gray bytes) when given."""
    if zone is not None:
        return _selection(zone, doc.width(), doc.height())
    sel = Selection()
    sel.select(0, 0, doc.width(), doc.height(), 255)
    return sel


def _layers(group):
    """The group's five develop layers by key, or None when it does not hold exactly them."""
    children = {child.name(): child for child in group.childNodes()}
    if sorted(children) != sorted(NAMES.values()):
        return None
    return {key: children[name] for key, name in NAMES.items()}


def _build(doc, develop, above=None, zone=None):
    """The develop group with all six layers; the dark and bright areas are read from the
    picture now (Reset builds them again after the photo changes). With `zone` every layer's
    selection is limited to it, so the controls reach only that part of the photo."""
    with _undeveloped(doc) as image:
        pass
    group = nodes.add_group(doc, doc.rootNode(), GROUP, above=above)
    group.setPassThroughMode(True)
    for key, filter_name, properties, area in tone.layers(
            develop, max(doc.width(), doc.height()), keep_neutral=True):
        selection = _whole(doc, zone) if area is None else _area_selection(image, area, zone)
        layer = doc.createFilterLayer(NAMES[key], nodes.configured_filter(filter_name, properties),
                                      selection)
        group.addChildNode(layer, None)
    return group


def apply(doc, develop, zone=None, rebuild=False):
    """Show these controls on the photo, live: the first time the group is built with all five
    layers; afterwards only each layer's filter and visibility change (no area is read again),
    so a slider can move the picture as it goes. A layer at zero is hidden. Returns the names of
    the shown layers, bottom first; with every control at zero nothing is built.

    `zone` (document-sized gray bytes, e.g. the user's selection) limits every control to that
    part of the photo; it is read when the group is built, so a new zone or none needs
    `rebuild` (a slider move keeps the zone the group was built with)."""
    group = find_group(doc)
    layers = _layers(group) if group is not None and not rebuild else None
    if layers is None:
        if develop.is_neutral():
            if group is not None:
                group.remove()
                doc.refreshProjection()
            return []
        stale = group
        group = _build(doc, develop, above=stale, zone=zone)
        if stale is not None:
            stale.remove()
        layers = _layers(group)
    else:
        for key, filter_name, properties, _area in tone.layers(
                develop, max(doc.width(), doc.height()), keep_neutral=True):
            layers[key].setFilter(nodes.configured_filter(filter_name, properties))
    visible = tone.shown(develop)
    for key, layer in layers.items():
        layer.setVisible(visible[key])
    doc.refreshProjection()
    return [NAMES[key] for key in tone.LAYER_KEYS if visible[key]]


def remove(doc):
    """Take the develop group out (Reset); False when there was none."""
    group = find_group(doc)
    if group is None:
        return False
    group.remove()
    doc.refreshProjection()
    return True
