from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (
    QGraphicsPixmapItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
)

from app.page_object_item import CORNERS, HANDLE_SIZE, build_text_font

HANDLE_COLOR = QColor(30, 120, 255)


class PageView(QGraphicsView):
    object_selected = Signal(str)               # obj_id, ou "" para desselecionar
    object_move_committed = Signal(str, tuple)
    object_resize_committed = Signal(str, tuple)
    object_double_clicked = Signal(str)
    empty_area_clicked = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setMouseTracking(True)
        self.setDragMode(QGraphicsView.NoDrag)

        self._zoom = 1.5
        self._objects = []
        self._background_item = None
        self._highlight = None

        self._selected_id = None
        self._live_item = None
        self._live_obj = None
        self._handle_items = {}

        self._drag_mode = None  # None | "move" | "resize"
        self._drag_corner = None
        self._drag_start_scene_pos = None
        self._drag_start_bbox = None

        self.click_mode = None  # None | "text" | "image"

    # ---------- Estado de página (modo "achatado", em repouso) ----------

    def set_page(self, qimage, objects, zoom):
        self._scene.clear()
        self._zoom = zoom
        self._objects = objects
        self._reset_selection_state()

        pixmap = QPixmap.fromImage(qimage)
        self._background_item = self._scene.addPixmap(pixmap)
        self._scene.setSceneRect(0, 0, pixmap.width(), pixmap.height())

        self._highlight = QGraphicsRectItem()
        self._highlight.setPen(QPen(HANDLE_COLOR, 1))
        self._highlight.setBrush(QBrush(QColor(30, 120, 255, 40)))
        self._highlight.setVisible(False)
        self._scene.addItem(self._highlight)

    def _reset_selection_state(self):
        self._selected_id = None
        self._live_item = None
        self._live_obj = None
        self._handle_items = {}
        self._drag_mode = None
        self._drag_corner = None

    # ---------- Seleção viva (um objeto interativo por vez) ----------

    def begin_live_object(self, preview_qimage, obj, zoom, image_pixmap=None):
        self._zoom = zoom
        self._selected_id = obj["id"]
        self._live_obj = dict(obj)

        pixmap = QPixmap.fromImage(preview_qimage)
        if self._background_item is None:
            self._background_item = self._scene.addPixmap(pixmap)
        else:
            self._background_item.setPixmap(pixmap)

        if self._live_item is not None:
            self._scene.removeItem(self._live_item)
        self._live_item = self._make_live_item(obj, image_pixmap)
        self._scene.addItem(self._live_item)
        self._position_live_item(obj["bbox"])
        self._create_handles()

    def end_live_object(self):
        if self._live_item is not None:
            self._scene.removeItem(self._live_item)
        for handle in self._handle_items.values():
            self._scene.removeItem(handle)
        self._reset_selection_state()

    def _make_live_item(self, obj, image_pixmap):
        if obj["type"] == "image":
            return QGraphicsPixmapItem(image_pixmap or QPixmap())
        item = QGraphicsTextItem(obj["text"])
        item.setFont(build_text_font(obj["family"], obj["bold"], obj["italic"], max(obj["size"] * self._zoom, 1)))
        item.setDefaultTextColor(QColor.fromRgbF(*obj["color"]))
        return item

    def _position_live_item(self, bbox):
        item = self._live_item
        x0, y0, x1, y1 = bbox
        target_w = max((x1 - x0) * self._zoom, 1.0)
        target_h = max((y1 - y0) * self._zoom, 1.0)
        natural = item.boundingRect()
        nw = natural.width() or 1
        nh = natural.height() or 1

        if isinstance(item, QGraphicsPixmapItem):
            item.setTransform(QTransform.fromScale(target_w / nw, target_h / nh))
        else:
            scale = target_h / nh if nh else 1
            item.setTransform(QTransform.fromScale(scale, scale))

        item.setPos(x0 * self._zoom, y0 * self._zoom)
        self._live_obj["bbox"] = bbox
        self._update_handles()

    def _create_handles(self):
        for handle in self._handle_items.values():
            self._scene.removeItem(handle)
        self._handle_items = {}
        for corner in CORNERS:
            handle = QGraphicsRectItem(-HANDLE_SIZE / 2, -HANDLE_SIZE / 2, HANDLE_SIZE, HANDLE_SIZE)
            handle.setBrush(QBrush(HANDLE_COLOR))
            handle.setPen(QPen(Qt.white, 1))
            handle.setZValue(1000)
            self._scene.addItem(handle)
            self._handle_items[corner] = handle
        self._update_handles()

    def _update_handles(self):
        if not self._live_item or not self._handle_items:
            return
        rect = self._live_item.sceneBoundingRect()
        positions = {
            "tl": rect.topLeft(),
            "tr": rect.topRight(),
            "bl": rect.bottomLeft(),
            "br": rect.bottomRight(),
        }
        for corner, point in positions.items():
            self._handle_items[corner].setPos(point)

    # ---------- Hit-testing ----------

    def _object_at(self, scene_pos):
        x, y = scene_pos.x(), scene_pos.y()
        for obj in reversed(self._objects):
            x0, y0, x1, y1 = (v * self._zoom for v in obj["bbox"])
            if x0 <= x <= x1 and y0 <= y <= y1:
                return obj
        return None

    def _handle_at(self, scene_pos):
        for corner, handle in self._handle_items.items():
            if handle.sceneBoundingRect().contains(scene_pos):
                return corner
        return None

    def _live_item_contains(self, scene_pos):
        return self._live_item is not None and self._live_item.sceneBoundingRect().contains(scene_pos)

    # ---------- Redimensionamento (âncora no canto oposto) ----------

    def _compute_resized_bbox(self, scene_pos):
        x0, y0, x1, y1 = self._drag_start_bbox
        px = scene_pos.x() / self._zoom
        py = scene_pos.y() / self._zoom
        min_size = 4.0

        anchors = {"br": (x0, y0), "bl": (x1, y0), "tr": (x0, y1), "tl": (x1, y1)}
        ax, ay = anchors[self._drag_corner]

        if self._live_obj["type"] == "image":
            orig_w = max(x1 - x0, 1.0)
            orig_h = max(y1 - y0, 1.0)
            aspect = orig_w / orig_h
            new_w = max(abs(px - ax), abs(py - ay) * aspect, min_size)
            new_h = new_w / aspect
        else:
            new_w = max(abs(px - ax), min_size)
            new_h = max(abs(py - ay), min_size)

        x_dir = 1 if self._drag_corner in ("br", "tr") else -1
        y_dir = 1 if self._drag_corner in ("bl", "br") else -1
        nx0, nx1 = (ax, ax + new_w) if x_dir > 0 else (ax - new_w, ax)
        ny0, ny1 = (ay, ay + new_h) if y_dir > 0 else (ay - new_h, ay)
        return (nx0, ny0, nx1, ny1)

    # ---------- Eventos de mouse ----------

    def mousePressEvent(self, event):
        pos = self.mapToScene(event.pos())

        if self.click_mode:
            self.empty_area_clicked.emit(pos.x() / self._zoom, pos.y() / self._zoom)
            return

        corner = self._handle_at(pos)
        if corner:
            self._drag_mode = "resize"
            self._drag_corner = corner
            self._drag_start_scene_pos = pos
            self._drag_start_bbox = self._live_obj["bbox"]
            return

        if self._live_item_contains(pos):
            self._drag_mode = "move"
            self._drag_start_scene_pos = pos
            self._drag_start_bbox = self._live_obj["bbox"]
            return

        obj = self._object_at(pos)
        if obj is None:
            if self._selected_id is not None:
                self.object_selected.emit("")
            return
        if obj["id"] != self._selected_id:
            self.object_selected.emit(obj["id"])

    def mouseDoubleClickEvent(self, event):
        pos = self.mapToScene(event.pos())
        if self._live_item_contains(pos) and self._live_obj and self._live_obj["type"] == "text":
            self.object_double_clicked.emit(self._live_obj["id"])
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        pos = self.mapToScene(event.pos())

        if self._drag_mode == "move":
            dx = (pos.x() - self._drag_start_scene_pos.x()) / self._zoom
            dy = (pos.y() - self._drag_start_scene_pos.y()) / self._zoom
            x0, y0, x1, y1 = self._drag_start_bbox
            self._position_live_item((x0 + dx, y0 + dy, x1 + dx, y1 + dy))
            return

        if self._drag_mode == "resize":
            self._position_live_item(self._compute_resized_bbox(pos))
            return

        if self._highlight is None:
            super().mouseMoveEvent(event)
            return

        obj = None if self.click_mode else self._object_at(pos)
        if obj and obj["id"] != self._selected_id:
            x0, y0, x1, y1 = (v * self._zoom for v in obj["bbox"])
            self._highlight.setRect(x0, y0, x1 - x0, y1 - y0)
            self._highlight.setVisible(True)
            self.viewport().setCursor(Qt.PointingHandCursor)
        else:
            self._highlight.setVisible(False)
            self.viewport().setCursor(Qt.CrossCursor if self.click_mode else Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_mode == "move":
            self.object_move_committed.emit(self._selected_id, self._live_obj["bbox"])
        elif self._drag_mode == "resize":
            self.object_resize_committed.emit(self._selected_id, self._live_obj["bbox"])
        self._drag_mode = None
        self._drag_corner = None
        super().mouseReleaseEvent(event)
