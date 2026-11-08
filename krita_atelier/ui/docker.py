"""Krita docker panel for Krita Atelier (placeholder until T6)."""
from krita import DockWidget, DockWidgetFactory, DockWidgetFactoryBase, Krita
from PyQt5.QtWidgets import QLabel, QVBoxLayout, QWidget

DOCKER_ID = "krita_atelier_docker"


class AtelierDocker(DockWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Krita Atelier")
        body = QWidget(self)
        layout = QVBoxLayout(body)
        layout.addWidget(QLabel("Krita Atelier is loading its tools..."))
        self.setWidget(body)

    def canvasChanged(self, canvas):  # required by DockWidget
        pass


def register():
    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory(DOCKER_ID, DockWidgetFactoryBase.DockRight, AtelierDocker)
    )
