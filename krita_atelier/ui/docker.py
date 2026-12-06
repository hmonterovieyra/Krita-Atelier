"""Krita docker for Krita Atelier: a thin DockWidget around `panel.AtelierPanel`.

Requires Krita; `register()` is called by the plugin's `__init__` when loaded by Krita.
"""
from krita import DockWidget, DockWidgetFactory, DockWidgetFactoryBase, Krita
from PyQt5.QtWidgets import QApplication, QScrollArea

from ..comfyui import server
from .i18n import tr
from .panel import AtelierPanel

DOCKER_ID = "krita_atelier_docker"


class AtelierDocker(DockWidget):
    def __init__(self):
        super().__init__()
        panel = AtelierPanel()
        self.setWindowTitle(tr("title", panel.lang))
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        self.setWidget(scroll)

    def canvasChanged(self, canvas):
        """Krita changed the image in front: each image keeps its own typed texts."""
        find_panel(self).on_active_document()


def find_panel(dock):
    return dock.widget().widget()


def stop_own_server():
    """Krita is quitting: stop only the ComfyUI this plugin started, never another one."""
    server.stop_server()


def register():
    app = QApplication.instance()
    if app is not None:
        app.aboutToQuit.connect(stop_own_server)
    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory(DOCKER_ID, DockWidgetFactoryBase.DockRight, AtelierDocker)
    )
