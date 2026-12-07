from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QComboBox


class _FocusWheel:
    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class ComboBox(_FocusWheel, QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
