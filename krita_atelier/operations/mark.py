"""One "Atelier mark" brush layer per operation: remove, replace, modify and add-object.

Every operation has its own layer and colour, so two marks can be painted at once and each job
uses only its own (the active selection is the fallback when that mark is missing or hidden).
The marks are only an input: all of them are hidden while an operation reads the image, the other
operations' marks are shown again afterwards, and only the mark of a successful job is discarded
(a failed job keeps it painted so the user can retry). The legacy single "Atelier mark" layer of
Phase 1 is renamed to the operation's mark the first time that operation asks for one.

Requires Krita and PyQt5; import only from code running inside Krita.
"""
from contextlib import contextmanager

from krita import ManagedColor, Selection
from PyQt5.QtCore import QByteArray
from PyQt5.QtGui import QColor, QImage

from ..workbench import nodes
from . import _krita, plan

OPERATIONS = ("remove", "replace", "modify", "add", "details", "integrate", "cleanup",
              "smooth")
MARK_LAYER = "Atelier mark"  # Phase 1 name, and prefix of the per-operation names
MARK_NAMES = {operation: f"{MARK_LAYER}: {operation}" for operation in OPERATIONS}
MARK_COLORS = {
    "remove": (230, 30, 30),   # red
    "replace": (40, 110, 230),  # blue
    "modify": (40, 170, 90),   # green
    "add": (235, 190, 30),     # yellow
    "details": (240, 140, 20),  # orange: what Enhance details repaints
    "integrate": (150, 70, 210),  # purple: the object Integrate blends into the scene
    "cleanup": (0, 200, 220),  # cyan: what Clean up the photo fills
    "smooth": (255, 90, 170),  # pink: what Smooth artifacts fills from around
}
MARK_OPACITY = 128  # about 50 %: the image stays visible under the paint
BRUSH_TOOL = "KritaShape/KisToolBrush"
ERASE_MODE = "erase_action"  # Krita's eraser-mode toggle (E)
_BINARY = bytes([0] + [255] * 255)  # any painted alpha marks the pixel


def check_operation(operation):
    if operation not in OPERATIONS:
        raise ValueError(f"unknown mark operation {operation!r}; expected one of {OPERATIONS}")
    return operation


def mark_name(operation):
    return MARK_NAMES[check_operation(operation)]


def mark_color(operation):
    return MARK_COLORS[check_operation(operation)]


def _is_mark(node):
    return (node.type() == "paintlayer"
            and (node.name() == MARK_LAYER or node.name().startswith(MARK_LAYER + ": ")))


def find_mark(doc, operation=None):
    """The mark of `operation`; without an operation, the first mark layer of any operation."""
    name = mark_name(operation) if operation is not None else None
    return next((node for node in doc.rootNode().childNodes()
                 if _is_mark(node) and (name is None or node.name() == name)), None)


def marks(doc):
    return [node for node in doc.rootNode().childNodes() if _is_mark(node)]


PREVIEW_LAYER = "Atelier preview"  # Detect's coloured preview (operations.preview)
POINTS_LAYER = "Atelier points"  # SAM's + / - points (operations.mask_points)
MASKS_GROUP_SUFFIX = " masks"  # "Atelier face N masks", "Atelier landscape masks"


def is_helper(node):
    """A layer the plugin shows over the photo while working, never part of the photo: a mark,
    the Detect preview, SAM's points or a group of masks (Portrait, Landscape)."""
    name = node.name()
    return (_is_mark(node) or name in (PREVIEW_LAYER, POINTS_LAYER)
            or (name.startswith("Atelier") and name.endswith(MASKS_GROUP_SUFFIX)))


def helpers(doc):
    return [node for node in doc.rootNode().childNodes() if is_helper(node)]


@contextmanager
def helpers_hidden(doc, hide=()):
    """Every helper (and the layers in `hide`) hidden while the photo is read, shown again
    afterwards: the one way the plugin reads what the photo is."""
    hidden = [node for node in helpers(doc) if node.visible()]
    hidden += [node for node in hide if node.visible() and node not in hidden]
    for node in hidden:
        node.setVisible(False)
    try:
        doc.refreshProjection()
        yield
    finally:
        for node in hidden:
            node.setVisible(True)
        if hidden:
            doc.refreshProjection()


def photo(doc, hide=()):
    """The photo as the screen shows it without the helpers (or `hide`), an ARGB32 QImage."""
    with helpers_hidden(doc, hide):
        return _krita.projection(doc)


def ensure_mark(doc, operation="remove"):
    """Create (or reuse and show) this operation's mark on top of the stack and make it active."""
    check_operation(operation)
    root = doc.rootNode()
    node = find_mark(doc, operation)
    if node is None:
        legacy = next((n for n in marks(doc) if n.name() == MARK_LAYER), None)
        if legacy is not None:  # Phase 1 document: keep the painted content, take it as this mark
            legacy.setName(mark_name(operation))
            node = legacy
    stack = [n for n in root.childNodes() if n.type() != "selectionmask"]
    if node is None:
        node = nodes.new_paint_layer(doc, mark_name(operation))
        root.addChildNode(node, stack[-1] if stack else None)
    elif not stack or stack[-1].uniqueId() != node.uniqueId():
        node.remove()
        others = [n for n in stack if n.uniqueId() != node.uniqueId()]
        root.addChildNode(node, others[-1] if others else None)
    node.setOpacity(MARK_OPACITY)
    node.setVisible(True)
    doc.setActiveNode(node)
    doc.refreshProjection()
    return node


def clear_mark(doc, operation="remove"):
    """Delete this operation's mark layer (and only it); False when there is none."""
    node = find_mark(doc, operation)
    if node is None:
        return False
    node.remove()
    doc.refreshProjection()
    return True


def discard_mark(doc, operation="remove"):
    """After a successful job the mark did its job: delete it (same as `clear_mark`)."""
    return clear_mark(doc, operation)


def _painted(doc, operation="remove", graded=False):
    """(alpha bytes, x, y, width, height) of the visible mark's painted pixels, or None. The
    alpha is binary (any paint marks the pixel), or as painted with `graded` (a softened edge
    stays soft)."""
    node = find_mark(doc, operation)
    if node is None or not node.visible():
        return None
    box = node.bounds()
    if box.width() <= 0 or box.height() <= 0:
        return None
    raw = bytes(node.pixelData(box.x(), box.y(), box.width(), box.height()))[3::4]
    alpha = raw.translate(_BINARY)
    if not alpha.strip(b"\x00"):
        return None
    return raw if graded else alpha, box.x(), box.y(), box.width(), box.height()


def mark_selection(doc, operation="remove"):
    """Selection of this operation's visible painted pixels, or None when nothing is painted;
    graded where the mark's edge was softened (Soften edge, Refine edge): the operations grow
    and feather it after, and a binary one turned a soft edge into a wider hard one."""
    painted = _painted(doc, operation, graded=True)
    if painted is None:
        return None
    alpha, x, y, width, height = painted
    selection = Selection()
    selection.setPixelData(QByteArray(alpha), x, y, width, height)
    return selection


def mark_bbox(doc, operation="add"):
    """(x, y, width, height) of the painted pixels of this mark in the document, or None."""
    painted = _painted(doc, operation)
    if painted is None:
        return None
    alpha, x, y, width, height = painted
    box = plan.paint_bbox(width, height, alpha)
    if box is None:
        return None
    return box[0] + x, box[1] + y, box[2], box[3]


def mask_selection(doc, operation="remove"):
    """The mask source for this operation: its painted mark, else the active selection, else None."""
    selection = mark_selection(doc, operation)
    if selection is not None:
        return selection
    selection = doc.selection()
    if selection is None or selection.width() <= 0 or selection.height() <= 0:
        return None
    return selection


@contextmanager
def hidden_marks(doc, operation="remove"):
    """Hide every helper (is_helper) while the operation reads the image (none may reach the
    engine).

    On failure all of them are shown again; on success the other operations' marks are shown and
    this operation's mark stays hidden (the caller discards it with `discard_mark`). With
    `operation=None` (a job without a mark of its own) every mark is shown again."""
    current = [node for node in helpers(doc) if node.visible()]  # points and masks too
    for node in current:
        node.setVisible(False)
    if current:
        doc.refreshProjection()
    try:
        yield
    except BaseException:
        for node in current:
            node.setVisible(True)
        if current:
            doc.refreshProjection()
        raise
    own = find_mark(doc, operation) if operation is not None else None
    own_id = own.uniqueId() if own is not None else None
    restored = [node for node in current if node.uniqueId() != own_id]
    for node in restored:
        node.setVisible(True)
    if restored:
        doc.refreshProjection()


def activate_brush(app, doc, operation="remove"):
    """Switch Krita to the freehand brush with this operation's colour and a size that suits the
    document. Needs a window with a view (absent when Krita runs headless); returns what could be
    done: {"tool": bool, "view": bool}."""
    return activate_colour(app, doc, mark_color(operation))


def activate_mark_tool(app, doc, operation, mode="add"):
    """This operation's mark (created or shown) as the active layer and the brush in its colour,
    the eraser or a blur brush (`mode`, MASK_MODES)."""
    node = ensure_mark(doc, operation)
    doc.setActiveNode(node)
    return activate_colour(app, doc, mark_color(operation), mode)


MASK_MODES = ("add", "erase", "soften", "line", "polygon")
LINE_TOOL = "KisToolPolyline"  # straight lines in the brush: click, click, double-click ends
POLYGON_TOOL = "KisToolSelectPolygonal"  # a polygon outline, painted in by fill_selection
SOFTEN_PRESETS = ("x) Filter Blur", "k) Blender Blur")  # Krita's brushes that blur what they
# pass over (the pixels and their alpha): a mask's edge becomes soft where it is brushed


def activate_colour(app, doc, color, mode="add"):
    """The freehand brush in `color` (r, g, b), plain and sized for the document; `mode` "erase"
    puts it in Krita's eraser mode (what it paints over is taken out), "soften" takes a blur
    brush (what it passes over is blurred), "line" Krita's polyline tool with that brush (straight
    lines, e.g. a cable) and "polygon" its polygonal selection tool (the caller paints each
    closed polygon into the mask: fill_selection)."""
    if mode not in MASK_MODES:
        raise ValueError(f"mode must be one of {MASK_MODES}, got {mode!r}")
    shape = {"line": LINE_TOOL, "polygon": POLYGON_TOOL}.get(mode)
    action = app.action(shape or BRUSH_TOOL)
    if action is not None and shape is None:
        action.trigger()
    window = app.activeWindow()
    view = window.activeView() if window is not None else None
    if view is not None and mode == "polygon":
        # the colour only: choosing a brush preset while a selection tool is active makes Krita
        # take the brush again, and the polygonal selection never showed
        view.setForeGroundColor(ManagedColor.fromQColor(QColor(*color), view.canvas()))
        erase = app.action(ERASE_MODE)
        if erase is not None and erase.isChecked():
            erase.trigger()  # the eraser mode off, like the plain brush does
    elif view is not None:
        _plain_brush(app, view)
        view.setForeGroundColor(ManagedColor.fromQColor(QColor(*color), view.canvas()))
        view.setBrushSize(float(plan.mark_brush_size(doc.width(), doc.height())))
        if mode == "soften":
            presets = app.resources("preset") or {}
            blur = next((presets[name] for name in SOFTEN_PRESETS if name in presets), None)
            if blur is not None:
                view.setCurrentBrushPreset(blur)
    eraser = app.action(ERASE_MODE)
    if mode == "erase" and eraser is not None and not eraser.isChecked():
        eraser.trigger()  # after the plain brush, which turns the eraser mode off
    if action is not None and shape is not None:
        action.trigger()  # last: nothing chosen after it takes the freehand brush back
    return {"tool": action is not None, "view": view is not None, "mode": mode}


MARK_PRESETS = ("b) Basic-1", "b) Basic-2 Opacity", "b) Basic-5 Size")


def _plain_brush(app, view):
    """A solid brush that paints: Krita keeps the last preset per device, and an eraser preset,
    the eraser mode (E) or another blending mode leaves a transparent mark layer empty."""
    presets = app.resources("preset") or {}
    preset = next((presets[name] for name in MARK_PRESETS if name in presets), None)
    if preset is not None:
        view.setCurrentBrushPreset(preset)
    erase = app.action(ERASE_MODE)
    if erase is not None and erase.isChecked():
        erase.trigger()
    view.setCurrentBlendingMode("normal")
    view.setPaintingOpacity(1.0)


def paint_union(doc, node, masks, color, add=True):
    """Paint the union of `masks` (Grayscale8, document size) into `node` in `color`, over what it
    holds (`add`) or instead of it."""
    from PyQt5.QtGui import QPainter
    from ..workbench import nodes
    width, height = doc.width(), doc.height()
    union = plan.union_masks(width, height, [bytes(nodes.gray_bytes(m)) for m in masks])
    paint = QImage(width, height, QImage.Format_ARGB32)
    paint.fill(QColor(*color))
    paint.setAlphaChannel(QImage(union, width, height, width, QImage.Format_Grayscale8).copy())
    if add:
        current = QImage(bytes(node.pixelData(0, 0, width, height)), width, height, width * 4,
                         QImage.Format_ARGB32).copy()
    else:
        current = QImage(width, height, QImage.Format_ARGB32)
        current.fill(QColor(0, 0, 0, 0))
    painter = QPainter(current)
    painter.drawImage(0, 0, paint)
    painter.end()
    current = current.convertToFormat(QImage.Format_ARGB32)
    node.setPixelData(QByteArray(bytes(current.constBits().asstring(width * height * 4))),
                      0, 0, width, height)


def mark_from_masks(doc, operation, masks):
    """Paint the union of `masks` (Grayscale8, document size) into this operation's mark in its
    colour, added to what is already painted; the mark is made active. Returns the mark layer."""
    node = ensure_mark(doc, operation)
    paint_union(doc, node, masks, mark_color(operation))
    doc.setActiveNode(node)
    doc.refreshProjection()
    return node


def mark_from_selection(doc, operation):
    """Paint the active selection (e.g. Detect -> Make it the selection) into this operation's
    mark, over what it holds, then deselect so the brush and the eraser can add or remove parts
    anywhere (Krita confines strokes to a live selection). Returns the mark layer, or None when
    nothing is selected."""
    from ..workbench import nodes
    selection = doc.selection()
    if selection is None or selection.width() <= 0 or selection.height() <= 0:
        return None
    width, height = doc.width(), doc.height()
    mask = nodes.gray_image(selection.pixelData(0, 0, width, height), width, height)
    node = mark_from_masks(doc, operation, [mask])
    doc.setSelection(None)  # Selection() would leave an empty live selection: nothing paints
    doc.refreshProjection()
    return node


def fill_selection(doc, node, color):
    """Paint the active selection into `node` in `color` (r, g, b), over what it holds
    (paint_union, like mark_from_selection), then deselect: an empty live selection would confine
    every brush stroke (nothing paints) and be taken as a job's area. False, and nothing done,
    without a selection."""
    from ..workbench import nodes
    selection = doc.selection()
    if selection is None or selection.width() <= 0 or selection.height() <= 0:
        return False
    width, height = doc.width(), doc.height()
    paint_union(doc, node, [nodes.gray_image(selection.pixelData(0, 0, width, height), width,
                                             height)], color)
    doc.setSelection(None)
    doc.refreshProjection()
    return True