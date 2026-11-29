"""A grid of locally rendered technique thumbnails for the user's subject.

Rendering runs one technique at a time in a worker thread (the engine must never run two jobs at
once on the 6 GB GPU) and the grid fills as each PNG arrives; the cache inside `thumbnails` makes
a second visit instant. The renderer is injectable so the widget can be driven in tests.
"""
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from .. import catalog, thumbnails
from .worker import start_async

THUMB_SIZE = 96
COLUMNS = 4


class ThumbnailGrid(QWidget):
    def __init__(self, language, engine, parent=None, cache_dir=None, renderer=None,
                 settings=None):
        super().__init__(parent)
        self._lang, self._engine = language, engine
        self._settings = settings
        self._cache_dir = cache_dir
        self._renderer = renderer or thumbnails.techniques
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._labels, self._queue, self._results = {}, [], {}
        self._subject, self._references, self._steps, self._size = "", (), 12, 384
        self._on_done = None

    def use_engine(self, engine):
        """Render later thumbnails with another client (the user changed the server URL)."""
        self._engine = engine

    def use_settings(self, settings):
        """Render later thumbnails with these settings (the model chosen for the techniques)."""
        self._settings = settings

    def name_of(self, technique):
        return catalog.load().get(technique).display_name(self._lang)

    def render(self, subject, technique_ids, references=(), steps=12, size=384, on_done=None):
        """Render (or reuse) one thumbnail per technique; `on_done(results)` on the GUI thread."""
        self._clear()
        self._subject, self._references = " ".join(subject.split()), references
        self._steps, self._size, self._on_done = steps, size, on_done
        self._queue = list(technique_ids)
        for index, technique in enumerate(self._queue):
            cell = QWidget(self)
            column = QVBoxLayout(cell)
            column.setContentsMargins(0, 0, 0, 0)
            image = QLabel(cell)
            image.setAlignment(Qt.AlignCenter)
            image.setFixedSize(THUMB_SIZE, THUMB_SIZE)
            image.setStyleSheet("border: 1px solid #888;")
            caption = QLabel(self.name_of(technique), cell)
            caption.setWordWrap(True)
            column.addWidget(image)
            column.addWidget(caption)
            self._grid.addWidget(cell, index // COLUMNS, index % COLUMNS)
            self._labels[technique] = image
        self._render_next()

    def _clear(self):
        self._labels, self._results = {}, {}
        while self._grid.count():
            item = self._grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _render_next(self):
        if not self._queue:
            if self._on_done is not None:
                self._on_done(dict(self._results))
            return
        technique = self._queue.pop(0)
        start_async(
            lambda: self._renderer(self._subject, [technique], self._engine,
                                   settings=self._settings, cache_dir=self._cache_dir,
                                   steps=self._steps, size=self._size,
                                   references=self._references),
            lambda rendered, error: self._shown(technique, rendered, error))

    def _shown(self, technique, rendered, error):
        try:
            path = (rendered or {}).get(technique) if error is None else None
            if path:
                pixmap = QPixmap(str(path))
                if not pixmap.isNull():
                    self._labels[technique].setPixmap(
                        pixmap.scaled(THUMB_SIZE, THUMB_SIZE, Qt.KeepAspectRatio,
                                      Qt.SmoothTransformation))
                    self._results[technique] = path
            self._render_next()
        except RuntimeError:  # the widget was deleted while the engine worked
            pass

    def results(self):
        return dict(self._results)

    def label_for(self, technique):
        return self._labels.get(technique)
