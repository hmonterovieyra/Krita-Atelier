"""Drag and drop of image files onto the docker's widgets.

Requires PyQt5; import only from code running inside Krita.
"""
from PyQt5.QtCore import QEvent, QObject

from . import payload


def _local_paths(mime):
    if not mime.hasUrls():
        return []
    return [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]


class ImageDropFilter(QObject):
    """Accepts drops of image files on the widget it watches and passes their paths to
    `on_images` (only the first one when `multiple` is False). Other drops are left to the widget,
    so a text field still takes dropped text."""

    def __init__(self, widget, on_images, multiple=True):
        super().__init__(widget)
        self._on_images, self._multiple = on_images, multiple
        widget.setAcceptDrops(True)
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind not in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            return False
        images = payload.dropped_images(_local_paths(event.mimeData()))
        if not images:
            return False
        event.acceptProposedAction()
        if kind == QEvent.Drop:
            self._on_images(images if self._multiple else images[:1])
        return True


def accept_image_drops(widget, on_images, multiple=True):
    """Let `widget` take dropped image files; the filter lives as long as the widget."""
    return ImageDropFilter(widget, on_images, multiple)
