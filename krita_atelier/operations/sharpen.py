"""Photo -> Sharpen: one sharpening layer in an "Atelier sharpen" group on top (imaging.sharpen),
live: moving the amount only changes its filter or its opacity; another method, or the high
pass at another radius, makes the layer again. And the retoucher's frequency separation.

The copies are taken from the picture as it shows without the plugin's marks, previews and its
own sharpening, so sharpening never sharpens itself. Requires Krita and PyQt5; import only from
code running inside Krita.
"""
from krita import Selection
from PyQt5.QtCore import QByteArray, Qt

from ..imaging import sharpen as sh
from ..vision import detect
from ..workbench import nodes
from . import _krita, preview

GROUP = "Atelier sharpen"
NAMES = {"high_pass": "High pass", "unsharp": "Unsharp mask", "edges": "Sharpen edges"}
SEPARATION = ("Frequency separation", "Low frequency", "High frequency")
EDGE_BLUR = 4  # the edges are read against the picture blurred this many px
_BUILT = {}  # document -> the Sharpen its layer was made for


def find_group(doc, name=GROUP):
    return next((node for node in nodes.top_level(doc) if node.name() == name), None)


def _picture(doc):
    """The picture as it shows, without the marks, the previews and the sharpening layers."""
    own = [node for node in (find_group(doc), find_group(doc, SEPARATION[0]))
           if node is not None and node.visible()]
    for node in own:
        node.setVisible(False)
    try:
        with preview.hidden(doc):
            return detect._canvas(doc)
    finally:
        for node in own:
            node.setVisible(True)


def _copy(doc, image, name, spec, parent):
    node = nodes.new_paint_layer(doc, name)
    node.setPixelData(QByteArray(nodes.bgra_bytes(image)), 0, 0, image.width(), image.height())
    parent.addChildNode(node, None)
    nodes.apply_filter(doc, node, spec.filter, spec.properties)
    nodes.style(node, blend=spec.blend, opacity=spec.opacity)
    return node


def _edges(image):
    """A graded selection of the picture's contours."""
    w, h = image.width(), image.height()
    gray = image.convertToFormat(image.Format_Grayscale8)
    blurred = nodes.blurred(gray, EDGE_BLUR).convertToFormat(image.Format_Grayscale8)
    edges = nodes.gray_image(sh.edge_mask(nodes.gray_bytes(gray), nodes.gray_bytes(blurred)), w, h)
    # widened: the unsharp mask darkens one side of a contour and lightens the other, both
    # must be inside (the mask alone covered only the step itself)
    wide = nodes.gray_bytes(nodes.blurred(edges, EDGE_BLUR).convertToFormat(gray.Format_Grayscale8))
    sel = Selection()
    sel.setPixelData(QByteArray(wide.translate(bytes(min(255, 4 * v) for v in range(256)))),
                     0, 0, w, h)
    return sel


def _build(doc, s):
    old = find_group(doc)
    picture = _picture(doc)
    group = nodes.add_group(doc, doc.rootNode(), GROUP, above=nodes.top_level(doc)[-1])
    group.setPassThroughMode(True)
    group.setVisible(False)  # built hidden: Krita recomputes the image once
    spec = sh.layer(s)
    if spec.copy:
        _copy(doc, picture, NAMES[s.method], spec, group)
    else:
        whole = Selection()
        whole.select(0, 0, doc.width(), doc.height(), 255)
        area = _edges(picture) if spec.area == "edges" else whole
        node = doc.createFilterLayer(NAMES[s.method],
                                     nodes.configured_filter(spec.filter, spec.properties), area)
        group.addChildNode(node, None)
    if old is not None:
        old.remove()
    group.setVisible(True)
    return group


def apply(doc, s):
    """Show the sharpening `s` (imaging.sharpen.Sharpen); returns the shown layer's name, or
    nothing at amount 0 (the layer hidden)."""
    group = find_group(doc)
    built = _BUILT.get(id(doc))
    if group is None or built is None or not group.childNodes() or sh.rebuild(built, s):
        group = _build(doc, s)
    node = group.childNodes()[0]
    spec = sh.layer(s)
    if spec.copy:
        node.setOpacity(spec.opacity)
    else:
        node.setFilter(nodes.configured_filter(spec.filter, spec.properties))
    node.setVisible(s.amount > 0)
    _BUILT[id(doc)] = s
    _krita.breathe()
    doc.refreshProjection()  # Krita does not redraw a filter layer whose filter changed
    return [node.name()] if s.amount > 0 else []


def remove(doc):
    """Take the sharpening out; False when there was none."""
    group = find_group(doc)
    _BUILT.pop(id(doc), None)
    if group is None:
        return False
    group.remove()
    doc.refreshProjection()
    return True


def separate(doc, radius):
    """The retoucher's frequency separation on top: "Low frequency" (the picture blurred) and
    "High frequency" (its high pass in Grain merge), which together show the picture as it was;
    paint on the low one to even the tones and keep the texture."""
    radius = max(1, int(radius))
    old = find_group(doc, SEPARATION[0])
    picture = _picture(doc)
    group = nodes.add_group(doc, doc.rootNode(), SEPARATION[0], above=nodes.top_level(doc)[-1])
    group.setVisible(False)
    low, high = sh.separation(radius)
    _copy(doc, picture, SEPARATION[1], low, group)
    _copy(doc, picture, SEPARATION[2], high, group)
    if old is not None:
        old.remove()
    group.setVisible(True)
    doc.refreshProjection()
    return group
