"""Painter/style picker widget: a menu by style or by painter, a search box, and the chosen
items with a weight each. The model lives in `catalog_menu` (pure)."""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from ..catalog import style_clashes
from . import catalog_menu, payload
from .i18n import tr

ID_ROLE = Qt.UserRole
PAINTING_MARK = "◆"  # a painter FLUX.2 Klein paints from a detail of a real painting


def _marked(name, painting):
    return f"{PAINTING_MARK} {name}" if painting else name


class CatalogPicker(QWidget):
    def __init__(self, lang="en", parent=None):
        super().__init__(parent)
        self.lang = lang
        self.selection = catalog_menu.Selection()
        self.selection_changed = None  # called after an item is added, removed or reweighted
        self._rows = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(tr("catalog_title", lang), self))

        top = QHBoxLayout()
        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText(tr("catalog_search", lang))
        self.search_edit.setClearButtonEnabled(True)
        self.mode_combo = QComboBox(self)
        self.mode_combo.addItem(tr("by_style", lang), "style")
        self.mode_combo.addItem(tr("by_painter", lang), "painter")
        top.addWidget(self.search_edit, 1)
        top.addWidget(self.mode_combo)
        layout.addLayout(top)

        self.tree = QTreeWidget(self)
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumHeight(180)
        layout.addWidget(self.tree)
        self.painting_legend = QLabel(tr("catalog_painting_legend", lang), self)
        self.painting_legend.setWordWrap(True)
        layout.addWidget(self.painting_legend)
        self.add_button = QPushButton(tr("catalog_add", lang), self)
        layout.addWidget(self.add_button)
        self.clash_label = QLabel(self)  # why a style was not added next to another
        self.clash_label.setWordWrap(True)
        self.clash_label.setStyleSheet("color: #c0392b;")
        self.clash_label.hide()
        layout.addWidget(self.clash_label)
        self.allow_clash = lambda: False  # the panel's Per region: two styles, two places

        layout.addWidget(QLabel(tr("catalog_selected", lang), self))
        self._selected_layout = QVBoxLayout()
        layout.addLayout(self._selected_layout)

        self.search_edit.textChanged.connect(self.refresh)
        self.mode_combo.currentIndexChanged.connect(self.refresh)
        self.tree.itemDoubleClicked.connect(lambda item, _col: self._add_item(item))
        self.add_button.clicked.connect(lambda: self._add_item(self.tree.currentItem()))
        self.refresh()

    # ----- browsing -----
    def mode(self):
        return self.mode_combo.currentData()

    def refresh(self):
        query = self.search_edit.text()
        nodes = catalog_menu.search(query, self.lang) if query.strip() else catalog_menu.tree(self.mode(), self.lang)
        self.tree.clear()
        for node in nodes:
            self.tree.addTopLevelItem(self._item(node))

    def _item(self, node):
        name = _marked(node.name, node.painting)
        label = f"{name}  ({node.detail})" if node.detail else name
        item = QTreeWidgetItem([label])
        item.setData(0, ID_ROLE, node.id)
        tip = self._painting_tip(node.kind, node.painting)
        if tip:
            item.setToolTip(0, tip)
        for child in node.children:
            item.addChild(self._item(child))
        return item

    def _painting_tip(self, kind, painting):
        if painting:
            return tr("catalog_painting_tooltip", self.lang).format(painting=painting)
        return "" if kind == "style" else tr("catalog_no_painting_tooltip", self.lang)

    def visible_ids(self):
        ids = []

        def walk(item):
            ids.append(item.data(0, ID_ROLE))
            for i in range(item.childCount()):
                walk(item.child(i))

        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))
        return ids

    # ----- selection -----
    def _add_item(self, item):
        if item is not None:
            self.choose(item.data(0, ID_ROLE))

    def choose(self, item_id, weight=catalog_menu.DEFAULT_WEIGHT):
        if item_id in self._rows:
            return
        other = None if self.allow_clash() else style_clashes.first_clash(item_id, self._rows)
        if other is not None:  # FLUX.2 Klein keeps only one of them
            self.clash_label.setText(tr("catalog_clash", self.lang,
                                        new=catalog_menu.display_name(item_id, self.lang),
                                        old=catalog_menu.display_name(other, self.lang)))
            self.clash_label.show()
            return
        self.clash_label.hide()
        self.selection.add(item_id, weight)
        row = QWidget(self)
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        spin = QDoubleSpinBox(row)
        spin.setRange(*payload.TECHNIQUE_WEIGHT_RANGE)
        spin.setSingleStep(0.1)
        spin.setDecimals(2)
        spin.setValue(weight)
        spin.valueChanged.connect(lambda value: self._reweight(item_id, value))
        remove = QPushButton(tr("remove_reference", self.lang), row)
        remove.clicked.connect(lambda: self.unchoose(item_id))
        painting = catalog_menu.painting_of(item_id)
        label = QLabel(_marked(catalog_menu.display_name(item_id, self.lang), painting), row)
        if painting:
            label.setToolTip(self._painting_tip("artist", painting))
        line.addWidget(label, 1)
        line.addWidget(spin)
        line.addWidget(remove)
        self._selected_layout.addWidget(row)
        self._rows[item_id] = (row, spin)
        self._changed()

    def _reweight(self, item_id, value):
        self.selection.set_weight(item_id, value)
        self._changed()

    def _changed(self):
        if self.selection_changed is not None:
            self.selection_changed()

    def unchoose(self, item_id):
        row = self._rows.pop(item_id, None)
        if row is not None:
            self.selection.remove(item_id)
            row[0].setParent(None)
            row[0].deleteLater()
            self._changed()

    def chosen(self):
        return self.selection.items()
