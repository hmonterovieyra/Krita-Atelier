"""Krita docker for Krita Atelier: a thin DockWidget around `panel.AtelierPanel`.

Requires Krita; `register()` is called by the plugin's `__init__` when loaded by Krita.
"""
from krita import DockWidget, DockWidgetFactory, DockWidgetFactoryBase, Krita
from PyQt5.QtWidgets import QScrollArea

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

    def canvasChanged(self, canvas):  # required by DockWidget; the panel reads the active document
        pass


def find_panel(dock):
    return dock.widget().widget()


def register():
    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory(DOCKER_ID, DockWidgetFactoryBase.DockRight, AtelierDocker)
    )
