"""The mask panel every tab with masks shares: show or hide the masks, hold to compare, one row
per mask (Add, Erase, Soften edge), then for the chosen mask what was found in it piece by piece
(each left in or out, or touched with the eraser to take it out whole) and Refine edge (feather,
hardness, shift). It only draws and reports: the tab decides what each action does.

Callbacks (set by the tab): on_show(shown), on_compare(pressed), on_edit(key, mode) with a mode
of operations.mark.MASK_MODES, "pick" (Touch to remove) or POINT_MODES (a point to take in or
to leave out, Find from points), on_piece(key, index, included),
on_refine(key, values) after the refine sliders rest a moment, on_refine_done(key) when the
refined mask is kept (another mask chosen, Keep or a brush).
"""
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QWidget,
                             QListWidget, QListWidgetItem, QPushButton, QSlider, QVBoxLayout)

from ..workbench import mask_edges

REFINE_DELAY_MS = 200
POINT_MODES = ("point_add", "point_subtract", "point_find")
_CSS_COLOURS = {"red": "#ff3c3c", "yellow": "#ffc800", "pink": "#e600c8", "cyan": "#00c8ff",
                "green": "#28c850", "purple": "#a050ff", "orange": "#ff8c00", "white": "#ffffff",
                "blue": "#283cff"}


class MaskPanel(QGroupBox):
    def __init__(self, t, items, parent=None, show_tooltip_key="portrait_masks_tooltip",
                 show_toggle=True):
        """`t` translates a key (with keyword arguments); `items` is [(key, name, colour name,
        the Add button's text key)] in the order shown. Without `show_toggle` there is no
        Show/Hide button (a mark: hidden it would not be used), only Hold to compare."""
        super().__init__(t("masks_title"), parent)
        self._t = t
        self.on_show = self.on_compare = self.on_edit = None
        self.on_refine = self.on_refine_done = self.on_piece = self.on_follow = None
        self._pieces = {}  # key -> [(name, included)]
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.show_button = QPushButton(t("portrait_masks_show"), self)
        self.show_button.setCheckable(True)
        self.show_button.setToolTip(t(show_tooltip_key))
        self.show_button.toggled.connect(self._shown)
        self.compare_button = QPushButton(t("portrait_compare"), self)
        self.compare_button.setToolTip(t("portrait_compare_tooltip"))
        self.compare_button.pressed.connect(lambda: self._call(self.on_compare, True))
        self.compare_button.released.connect(lambda: self._call(self.on_compare, False))
        row.addWidget(self.show_button, 1)
        row.addWidget(self.compare_button)
        self.show_button.setVisible(show_toggle)
        layout.addLayout(row)
        self.add_buttons, self.erase_buttons, self.soften_buttons, self.chips = {}, {}, {}, {}
        self.line_buttons, self.polygon_buttons, self.polygon_minus_buttons = {}, {}, {}
        rows = QFormLayout()
        for key, name, colour, add_key in items:
            chip = QLabel(f"<span style='color:{_CSS_COLOURS.get(colour, colour)}'>■</span> "
                          f"{name}", self)
            add = QPushButton(t(add_key, colour=t("colour." + colour)), self)
            add.setToolTip(t("portrait_edit_mask_tooltip"))
            add.clicked.connect(lambda _c=False, k=key: self._edit(k, "add"))
            erase = QPushButton(t("mask_erase"), self)
            erase.setToolTip(t("mask_erase_tooltip"))
            erase.clicked.connect(lambda _c=False, k=key: self._edit(k, "erase"))
            soften = QPushButton(t("mask_soften"), self)
            soften.setToolTip(t("mask_soften_tooltip"))
            soften.clicked.connect(lambda _c=False, k=key: self._edit(k, "soften"))
            line = QPushButton(t("mask_line"), self)
            line.setToolTip(t("mask_line_tooltip"))
            line.clicked.connect(lambda _c=False, k=key: self._edit(k, "line"))
            polygon = QPushButton(t("mask_polygon"), self)
            polygon.setToolTip(t("mask_polygon_tooltip"))
            polygon.clicked.connect(lambda _c=False, k=key: self._edit(k, "polygon"))
            polygon_minus = QPushButton(t("mask_polygon_minus"), self)
            polygon_minus.setToolTip(t("mask_polygon_minus_tooltip"))
            polygon_minus.clicked.connect(lambda _c=False, k=key: self._edit(k, "polygon_erase"))
            polygon_minus.setObjectName("mask_polygon_minus")
            add.setObjectName(add_key)  # like the panel's other buttons: named by their text key
            erase.setObjectName("mask_erase")
            soften.setObjectName("mask_soften")
            line.setObjectName("mask_line")
            polygon.setObjectName("mask_polygon")
            buttons = QHBoxLayout()
            buttons.addWidget(add, 1)
            buttons.addWidget(erase)
            buttons.addWidget(soften)
            buttons.addWidget(line)
            buttons.addWidget(polygon)
            buttons.addWidget(polygon_minus)
            rows.addRow(chip, buttons)
            self.chips[key], self.add_buttons[key] = chip, add
            self.erase_buttons[key], self.soften_buttons[key] = erase, soften
            self.line_buttons[key], self.polygon_buttons[key] = line, polygon
            self.polygon_minus_buttons[key] = polygon_minus
        layout.addLayout(rows)
        chosen_row = QWidget(self)  # which mask the pieces and Refine edge are for
        chosen = QFormLayout(chosen_row)
        chosen.setContentsMargins(0, 0, 0, 0)
        self.refine_combo = QComboBox(chosen_row)
        for key, name, _colour, _add in items:
            self.refine_combo.addItem(name, key)
        self._refining = self.refine_combo.currentData()
        self.refine_combo.currentIndexChanged.connect(self._chosen)
        chosen.addRow(t("refine_mask"), self.refine_combo)
        layout.addWidget(chosen_row)
        chosen_row.setVisible(len(items) > 1)  # one mask: nothing to choose
        self.found_box = QGroupBox(t("pieces_title"), self)
        self.found_box.setToolTip(t("pieces_tooltip"))
        found = QVBoxLayout(self.found_box)
        self.pieces_list = QListWidget(self.found_box)
        self.pieces_list.setMaximumHeight(120)
        self.pieces_list.itemChanged.connect(self._piece_changed)
        found.addWidget(self.pieces_list)
        self.pick_button = QPushButton(t("pieces_pick"), self.found_box)
        self.pick_button.setToolTip(t("pieces_pick_tooltip"))
        self.pick_button.clicked.connect(lambda: self._edit(self._refining, "pick"))
        found.addWidget(self.pick_button)
        layout.addWidget(self.found_box)
        self.found_box.setVisible(False)
        points = QGroupBox(t("points_title"), self)  # SAM from points painted on the photo
        points.setToolTip(t("points_tooltip"))
        points_row = QHBoxLayout(points)
        self.point_buttons = {}
        for mode in POINT_MODES:
            button = QPushButton(t("points_" + mode[len("point_"):]), points)
            button.setObjectName("points_" + mode[len("point_"):])
            button.setToolTip(t("points_" + mode[len("point_"):] + "_tooltip"))
            button.clicked.connect(lambda _c=False, m=mode: self._edit(self._refining, m))
            points_row.addWidget(button, 1 if mode == "point_find" else 0)
            self.point_buttons[mode] = button
        layout.addWidget(points)
        refine = QGroupBox(t("refine_title"), self)
        refine.setToolTip(t("refine_tooltip"))
        form = QFormLayout(refine)
        self.refine_sliders = {}
        for control in mask_edges.CONTROLS:
            slider = QSlider(Qt.Horizontal, refine)
            slider.setRange(*mask_edges.RANGES[control])
            label = QLabel("0", refine)
            label.setMinimumWidth(32)
            slider.valueChanged.connect(lambda v, lb=label: lb.setText(str(v)))
            slider.valueChanged.connect(lambda _v: self._timer.start())
            slider.setToolTip(t("refine_" + control + "_tooltip"))
            line = QHBoxLayout()
            line.addWidget(slider, 1)
            line.addWidget(label)
            form.addRow(t("refine_" + control), line)
            self.refine_sliders[control] = (slider, label)
        self.refine_reset_button = QPushButton(t("refine_keep"), refine)
        self.refine_reset_button.setToolTip(t("refine_keep_tooltip"))
        self.refine_reset_button.clicked.connect(self.keep_refined)
        form.addRow(self.refine_reset_button)
        self.follow_button = QPushButton(t("refine_follow"), refine)
        self.follow_button.setToolTip(t("refine_follow_tooltip"))
        self.follow_button.clicked.connect(self._follow)
        form.addRow(self.follow_button)
        layout.addWidget(refine)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(REFINE_DELAY_MS)
        self._timer.timeout.connect(self._refine_now)

    # -- state the tab sets ------------------------------------------------------------------

    def set_shown(self, shown):
        """The Show/Hide button's state and text, without telling the tab."""
        self.show_button.blockSignals(True)
        self.show_button.setChecked(shown)
        self.show_button.setText(self._t("portrait_masks_hide" if shown else "portrait_masks_show"))
        self.show_button.blockSignals(False)

    def set_pieces(self, key, pieces):
        """What `key`'s mask was found as: [(name, included)]; [] when it has no pieces."""
        self._pieces[key] = list(pieces)
        if key == self._refining:
            self._show_pieces()

    def set_piece_included(self, key, index, included):
        name, _old = self._pieces[key][index]
        self._pieces[key][index] = (name, included)
        if key == self._refining:
            self._show_pieces()

    def pieces(self, key):
        return list(self._pieces.get(key, []))

    def refine_values(self):
        return {c: s.value() for c, (s, _l) in self.refine_sliders.items() if s.value()}

    def reset_refine(self):
        """The refine sliders back to zero without refining (the mask stays as it is)."""
        self._timer.stop()
        for slider, label in self.refine_sliders.values():
            slider.blockSignals(True)
            slider.setValue(0)
            label.setText("0")
            slider.blockSignals(False)

    def keep_refined(self):
        """Keep the mask as refined: the sliders start again from it."""
        if self._timer.isActive():
            self._timer.stop()
            self._refine_now()
        had = bool(self.refine_values())
        self.reset_refine()
        if had:
            self._call(self.on_refine_done, self._refining)

    # -- inside ------------------------------------------------------------------------------

    @staticmethod
    def _call(callback, *args):
        if callback is not None:
            callback(*args)

    def _shown(self, shown):
        self.set_shown(shown)
        self._call(self.on_show, shown)

    def _follow(self):
        self.keep_refined()  # BiRefNet follows the photo from the edge as it is shown
        self._call(self.on_follow, self._refining)

    def _edit(self, key, mode):
        self.keep_refined()  # a brush on a refined mask paints on what is shown
        self._call(self.on_edit, key, mode)

    def _chosen(self, _index):
        self.keep_refined()
        self._refining = self.refine_combo.currentData()
        self._show_pieces()

    def _show_pieces(self):
        pieces = self._pieces.get(self._refining, [])
        self.pieces_list.blockSignals(True)
        self.pieces_list.clear()
        for name, included in pieces:
            item = QListWidgetItem(name, self.pieces_list)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if included else Qt.Unchecked)
        self.pieces_list.blockSignals(False)
        self.found_box.setVisible(bool(pieces))

    def _piece_changed(self, item):
        index = self.pieces_list.row(item)
        included = item.checkState() == Qt.Checked
        name, _old = self._pieces[self._refining][index]
        self._pieces[self._refining][index] = (name, included)
        self.keep_refined()
        self._call(self.on_piece, self._refining, index, included)

    def _refine_now(self):
        self._call(self.on_refine, self._refining, self.refine_values())
