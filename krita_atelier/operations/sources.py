"""Several images in one document. Every layer a job adds is tagged with the image it came from
("Removed object · foto bar"); one image can then be consolidated into a "Final image · <image>"
layer made of that image and its own changes only.

The images are the user's layers (any top-level layer the plugin did not make, untagged); a layer
the plugin made belongs to the images in its tag. Marks, the Detect preview and the points layer
are never tagged.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from .. import export_names
from ..workbench import nodes
from . import _krita, finishing, mark, preview, selective_color

FINAL_LAYER = "Final image"
OWN_PREFIX = "Atelier "  # the plugin's previews and masks ("Atelier landscape", "Atelier face 1")
POINTS_LAYER = "Atelier points"  # operations.mask_points.LAYER: SAM's points, never an image
FLAT_LAYER = "Flat image"  # what the screen showed, as one layer (flatten_visible)


class NothingVisible(ValueError):
    ui_key = "error_flat_nothing"
_PLUGIN_NAMES = set(finishing.NAMES) | set(selective_color.LAYERS) | {FINAL_LAYER}


def _layers(doc):
    """The top-level layers without marks, the preview and the selection pseudo node."""
    helpers = {node.uniqueId() for node in mark.marks(doc)}
    return [node for node in nodes.top_level(doc)
            if node.name() not in (preview.PREVIEW_LAYER, POINTS_LAYER)
            and node.uniqueId() not in helpers]


def _image_of(node):
    """[the image] for one of the user's layers, the tagged images for a plugin layer, or []."""
    base, tagged = export_names.untag(node.name())
    if tagged:
        return tagged
    if export_names.is_generated(base) or base in _PLUGIN_NAMES or base.startswith(OWN_PREFIX):
        return []
    return [node.name()]


def _unique(names):
    out = []
    for name in names:
        if name not in out:
            out.append(name)
    return out


def image_sources(doc):
    """Every image of the document, bottom to top."""
    return _unique(name for node in _layers(doc) for name in _image_of(node))


def visible_sources(doc):
    """The images a job reads now: those of the visible layers."""
    return _unique(name for node in _layers(doc) if node.visible() for name in _image_of(node))


def snapshot(doc):
    """What a job starts from: its layers and the images it reads."""
    return {"ids": {node.uniqueId() for node in nodes.top_level(doc)},
            "sources": visible_sources(doc)}


def tag_new(doc, before):
    """Tag the layers added since `before` (a snapshot) with the images the job read; returns
    their new names."""
    if not before["sources"]:
        return []
    names = []
    for node in _layers(doc):
        if node.uniqueId() in before["ids"]:
            continue
        node.setName(export_names.tag(node.name(), before["sources"]))
        names.append(node.name())
    return names


def _members(doc, source):
    return [node for node in _layers(doc)
            if source in _image_of(node) and export_names.untag(node.name())[0] != FINAL_LAYER]


def _helper(node):
    """A layer the plugin shows over the photo while working: a mark, the Detect preview, SAM's
    points or a group of masks (Portrait, Landscape)."""
    name = node.name()
    return (name in (preview.PREVIEW_LAYER, POINTS_LAYER) or mark._is_mark(node)
            or (name.startswith("Atelier") and name.endswith(" masks")))


def photo_projection(doc, hide=()):
    """What the screen shows without the plugin's marks, masks, points or Detect preview, nor the
    layers in `hide`; they are shown again afterwards."""
    hidden = [node for node in nodes.top_level(doc) if _helper(node) and node.visible()]
    hidden += [node for node in hide if node.visible() and node not in hidden]
    for node in hidden:
        node.setVisible(False)
    try:
        doc.refreshProjection()
        return _krita.projection(doc)
    finally:
        for node in hidden:
            node.setVisible(True)
        if hidden:
            doc.refreshProjection()


def _free_name(doc, base):
    taken = {node.name() for node in nodes.top_level(doc)}
    if base not in taken:
        return base
    return next(f"{base} {n}" for n in range(2, len(taken) + 3) if f"{base} {n}" not in taken)


def flatten_visible(doc):
    """Add "Flat image" (then "Flat image 2", ...) with what the screen shows, without the
    plugin's marks, masks, points or Detect preview; it sits under them, above every other
    layer, and the layers that went into it are hidden (never deleted). Returns the layer."""
    top = nodes.top_level(doc)
    content = [node for node in top if not _helper(node) and node.visible()]
    if not content:
        raise NothingVisible("nothing visible to flatten")
    image = photo_projection(doc)
    under = [node for node in top if not _helper(node)][-1]
    layer = nodes.add_paint_layer(doc, doc.rootNode(), _free_name(doc, FLAT_LAYER), image,
                                  above=under)
    for node in content:
        node.setVisible(False)
    doc.refreshProjection()
    return layer


def flatten_all(doc):
    """Flatten completely: the document becomes one "Flat image" layer with everything the
    screen shows (the plugin's previews included), without its marks, masks, points and Detect
    preview; hidden layers are dropped. Returns the layer."""
    top = nodes.top_level(doc)
    if not [node for node in top if not _helper(node) and node.visible()]:
        raise NothingVisible("nothing visible to flatten")
    for node in top:
        if _helper(node):
            node.remove()
    _krita.breathe()
    image = _krita.projection(doc)
    _krita.breathe()
    for node in nodes.top_level(doc):
        node.remove()
    layer = nodes.add_paint_layer(doc, doc.rootNode(), FLAT_LAYER, image)
    doc.refreshProjection()
    return layer


def consolidate(doc, source):
    """Add "Final image · <source>" on top: what that image and its own visible changes show,
    without the other images, the marks or the preview. The layers that went into it are hidden
    (never deleted); a previous final of that image is replaced."""
    if source not in image_sources(doc):
        raise ValueError(f"no image named {source!r} in this document")
    final_name = export_names.tag(FINAL_LAYER, [source])
    for node in _layers(doc):
        if node.name() == final_name:
            node.remove()
    members = _members(doc, source)
    member_ids = {node.uniqueId() for node in members}
    others = [node for node in nodes.top_level(doc)
              if node.uniqueId() not in member_ids and node.visible()]
    for node in others:
        node.setVisible(False)
    try:
        image = _krita.projection(doc)
    finally:
        for node in others:
            node.setVisible(True)
    layer = _krita.add_top_layer(doc, final_name, image)
    for node in members:
        node.setVisible(False)
    doc.refreshProjection()
    return layer
