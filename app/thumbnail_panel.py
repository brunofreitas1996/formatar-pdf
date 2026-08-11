from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QMenu


class ThumbnailPanel(QListWidget):
    page_selected = Signal(int)
    order_changed = Signal(list)
    delete_requested = Signal(int)
    rotate_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setIconSize(QSize(90, 120))
        self.setSpacing(6)
        self.setContextMenuPolicy(Qt.CustomContextMenu)

        self.currentRowChanged.connect(self._on_row_changed)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.model().rowsMoved.connect(self._on_rows_moved)

    def populate(self, thumbnails):
        self.blockSignals(True)
        self.clear()
        for i, pix in enumerate(thumbnails):
            item = QListWidgetItem(QIcon(pix), f"Página {i + 1}")
            item.setData(Qt.UserRole, i)
            self.addItem(item)
        self.blockSignals(False)

    def _on_row_changed(self, row):
        if row >= 0:
            self.page_selected.emit(row)

    def _on_rows_moved(self, *_args):
        order = [self.item(i).data(Qt.UserRole) for i in range(self.count())]
        for i in range(self.count()):
            self.item(i).setText(f"Página {i + 1}")
        self.order_changed.emit(order)

    def _show_context_menu(self, pos):
        item = self.itemAt(pos)
        if not item:
            return
        index = self.row(item)
        menu = QMenu(self)
        rotate_action = menu.addAction("Girar 90°")
        delete_action = menu.addAction("Excluir página")
        action = menu.exec(self.mapToGlobal(pos))
        if action == rotate_action:
            self.rotate_requested.emit(index)
        elif action == delete_action:
            self.delete_requested.emit(index)
