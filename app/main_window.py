from PySide6.QtGui import QAction, QIcon, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStatusBar,
    QToolBar,
)

from app.page_view import PageView
from app.pdf_document import PDFDocument
from app.text_edit_dialog import AddTextDialog, TextEditDialog
from app.thumbnail_panel import ThumbnailPanel

ZOOM_STEP = 0.25
ZOOM_MIN = 0.5
ZOOM_MAX = 4.0
DEFAULT_ZOOM = 1.5
THUMB_ZOOM = 0.25


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Editor de PDF")
        self.resize(1200, 800)

        self.pdf = PDFDocument()
        self.current_index = 0
        self.zoom = DEFAULT_ZOOM
        self.selected_object_id = None

        self.page_view = PageView()
        self.thumb_panel = ThumbnailPanel()

        splitter = QSplitter()
        splitter.addWidget(self.thumb_panel)
        splitter.addWidget(self.page_view)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([180, 1000])
        self.setCentralWidget(splitter)

        self._build_toolbar()
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Abra um PDF para começar.")

        self.page_view.object_selected.connect(self._on_object_selected)
        self.page_view.object_move_committed.connect(self._on_object_move_committed)
        self.page_view.object_resize_committed.connect(self._on_object_resize_committed)
        self.page_view.object_double_clicked.connect(self._on_object_double_clicked)
        self.page_view.empty_area_clicked.connect(self._on_empty_area_clicked)
        self.thumb_panel.page_selected.connect(self._on_thumb_selected)
        self.thumb_panel.order_changed.connect(self._on_order_changed)
        self.thumb_panel.delete_requested.connect(self._on_delete_page)
        self.thumb_panel.rotate_requested.connect(self._on_rotate_page)

        self._set_actions_enabled(False)
        self._set_selection_actions_enabled(False)

    def _build_toolbar(self):
        tb = QToolBar("Ferramentas")
        tb.setMovable(False)
        self.addToolBar(tb)

        self.act_open = QAction("Abrir", self)
        self.act_open.triggered.connect(self.open_file)
        tb.addAction(self.act_open)

        self.act_save = QAction("Salvar", self)
        self.act_save.triggered.connect(self.save_file)
        tb.addAction(self.act_save)

        self.act_save_as = QAction("Salvar Como", self)
        self.act_save_as.triggered.connect(self.save_file_as)
        tb.addAction(self.act_save_as)

        tb.addSeparator()

        self.act_add_text = QAction("Adicionar Texto", self)
        self.act_add_text.setCheckable(True)
        self.act_add_text.toggled.connect(self._toggle_add_text_mode)
        tb.addAction(self.act_add_text)

        self.act_add_image = QAction("Adicionar Imagem", self)
        self.act_add_image.setCheckable(True)
        self.act_add_image.toggled.connect(self._toggle_add_image_mode)
        tb.addAction(self.act_add_image)

        tb.addSeparator()

        self.act_bring_front = QAction("Trazer para Frente", self)
        self.act_bring_front.triggered.connect(self._on_bring_front)
        tb.addAction(self.act_bring_front)

        self.act_send_back = QAction("Enviar para Trás", self)
        self.act_send_back.triggered.connect(self._on_send_back)
        tb.addAction(self.act_send_back)

        tb.addSeparator()

        self.act_delete_page = QAction("Excluir Página", self)
        self.act_delete_page.triggered.connect(lambda: self._on_delete_page(self.current_index))
        tb.addAction(self.act_delete_page)

        self.act_rotate_page = QAction("Girar Página", self)
        self.act_rotate_page.triggered.connect(lambda: self._on_rotate_page(self.current_index))
        tb.addAction(self.act_rotate_page)

        tb.addSeparator()

        self.act_zoom_out = QAction("Zoom -", self)
        self.act_zoom_out.triggered.connect(lambda: self._change_zoom(-ZOOM_STEP))
        tb.addAction(self.act_zoom_out)

        self.act_zoom_in = QAction("Zoom +", self)
        self.act_zoom_in.triggered.connect(lambda: self._change_zoom(ZOOM_STEP))
        tb.addAction(self.act_zoom_in)

        self._editable_actions = [
            self.act_save,
            self.act_save_as,
            self.act_add_text,
            self.act_add_image,
            self.act_delete_page,
            self.act_rotate_page,
            self.act_zoom_in,
            self.act_zoom_out,
        ]

    def _set_actions_enabled(self, enabled):
        for action in self._editable_actions:
            action.setEnabled(enabled)

    def _set_selection_actions_enabled(self, enabled):
        self.act_bring_front.setEnabled(enabled)
        self.act_send_back.setEnabled(enabled)

    # ---------- Arquivo ----------

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir PDF", "", "PDF (*.pdf)")
        if not path:
            return
        try:
            self.pdf.open(path)
        except Exception as exc:
            QMessageBox.critical(self, "Erro ao abrir", str(exc))
            return
        self.current_index = 0
        self._set_actions_enabled(True)
        self._refresh_all()

    def save_file(self):
        if not self.pdf.doc:
            return
        try:
            self.pdf.save()
        except Exception as exc:
            QMessageBox.critical(self, "Erro ao salvar", str(exc))
            return
        self.statusBar().showMessage(f"Salvo em {self.pdf.path}", 4000)

    def save_file_as(self):
        if not self.pdf.doc:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Salvar Como", "", "PDF (*.pdf)")
        if not path:
            return
        try:
            self.pdf.save(path)
        except Exception as exc:
            QMessageBox.critical(self, "Erro ao salvar", str(exc))
            return
        self.statusBar().showMessage(f"Salvo em {path}", 4000)

    # ---------- Seleção / manipulação de objetos ----------

    def _select_object(self, obj_id):
        obj = self.pdf.get_object(self.current_index, obj_id)
        if obj is None:
            self._deselect_object()
            return
        preview = self.pdf.render_preview_excluding(self.current_index, self.zoom, obj_id)
        image_pixmap = self.pdf.image_pixmap(obj) if obj["type"] == "image" else None
        self.page_view.begin_live_object(preview, obj, self.zoom, image_pixmap)
        self.selected_object_id = obj_id
        self._set_selection_actions_enabled(True)
        hint = ", duplo-clique para editar o texto" if obj["type"] == "text" else ""
        self.statusBar().showMessage(
            "Objeto selecionado — arraste para mover, use as alças para redimensionar" + hint
        )

    def _deselect_object(self):
        self.page_view.end_live_object()
        self.selected_object_id = None
        self._set_selection_actions_enabled(False)
        self._refresh_page()

    def _on_object_selected(self, obj_id):
        if obj_id:
            self._select_object(obj_id)
        else:
            self._deselect_object()

    def _on_object_move_committed(self, obj_id, new_bbox):
        self.pdf.move_object(self.current_index, obj_id, new_bbox)
        self._refresh_thumb(self.current_index)
        self._select_object(obj_id)

    def _on_object_resize_committed(self, obj_id, new_bbox):
        self.pdf.resize_object(self.current_index, obj_id, new_bbox)
        self._refresh_thumb(self.current_index)
        self._select_object(obj_id)

    def _on_object_double_clicked(self, obj_id):
        obj = self.pdf.get_object(self.current_index, obj_id)
        if obj is None:
            return
        dlg = TextEditDialog(obj, self)
        if dlg.exec() == TextEditDialog.Accepted:
            text, family, size, color, bold, italic = dlg.values()
            self.pdf.set_text_object_style(
                self.current_index, obj_id, text=text, family=family, size=size,
                color=color, bold=bold, italic=italic,
            )
            self._refresh_thumb(self.current_index)
        self._select_object(obj_id)

    def _on_bring_front(self):
        if not self.selected_object_id:
            return
        self.pdf.bring_to_front(self.current_index, self.selected_object_id)
        self._refresh_thumb(self.current_index)
        self._select_object(self.selected_object_id)

    def _on_send_back(self):
        if not self.selected_object_id:
            return
        self.pdf.send_to_back(self.current_index, self.selected_object_id)
        self._refresh_thumb(self.current_index)
        self._select_object(self.selected_object_id)

    # ---------- Adicionar texto/imagem novos ----------

    def _toggle_add_text_mode(self, checked):
        if checked:
            self.act_add_image.setChecked(False)
            if self.selected_object_id:
                self._deselect_object()
            self.page_view.click_mode = "text"
        elif self.page_view.click_mode == "text":
            self.page_view.click_mode = None

    def _toggle_add_image_mode(self, checked):
        if checked:
            self.act_add_text.setChecked(False)
            if self.selected_object_id:
                self._deselect_object()
            self.page_view.click_mode = "image"
        elif self.page_view.click_mode == "image":
            self.page_view.click_mode = None

    def _on_empty_area_clicked(self, x, y):
        mode = self.page_view.click_mode
        if mode == "text":
            self._add_text_at(x, y)
        elif mode == "image":
            self._add_image_at(x, y)

    def _add_text_at(self, x, y):
        dlg = AddTextDialog(self)
        if dlg.exec() == AddTextDialog.Accepted:
            text, family, size, color, bold, italic = dlg.values()
            if text.strip():
                self.pdf.add_text_object(self.current_index, x, y, text, family, size, color, bold, italic)
                self._refresh_page()
                self._refresh_thumb(self.current_index)
        self.act_add_text.setChecked(False)

    def _add_image_at(self, x, y):
        path, _ = QFileDialog.getOpenFileName(
            self, "Selecionar imagem", "", "Imagens (*.png *.jpg *.jpeg *.bmp)"
        )
        if path:
            self.pdf.add_image_object(self.current_index, x, y, path)
            self._refresh_page()
            self._refresh_thumb(self.current_index)
        self.act_add_image.setChecked(False)

    # ---------- Páginas ----------

    def _on_delete_page(self, index):
        if not self.pdf.doc or self.pdf.page_count <= 1:
            QMessageBox.warning(self, "Aviso", "O documento precisa ter ao menos uma página.")
            return
        confirm = QMessageBox.question(self, "Excluir página", f"Excluir a página {index + 1}?")
        if confirm != QMessageBox.Yes:
            return
        self.pdf.delete_page(index)
        self.current_index = min(index, self.pdf.page_count - 1)
        self._refresh_all()

    def _on_rotate_page(self, index):
        if not self.pdf.doc:
            return
        self.pdf.rotate_page(index)
        self._refresh_all()

    def _on_order_changed(self, order):
        self.pdf.reorder(order)
        self.current_index = 0
        self._refresh_all()

    def _on_thumb_selected(self, index):
        if index == self.current_index:
            return
        self.current_index = index
        self._refresh_page()

    # ---------- Zoom ----------

    def _change_zoom(self, delta):
        new_zoom = max(ZOOM_MIN, min(ZOOM_MAX, self.zoom + delta))
        if new_zoom != self.zoom:
            self.zoom = new_zoom
            self._refresh_page()

    # ---------- Atualização de tela ----------

    def _refresh_all(self):
        self._refresh_thumbnails()
        self._refresh_page()

    def _refresh_page(self):
        if not self.pdf.doc or self.pdf.page_count == 0:
            return
        self.selected_object_id = None
        self._set_selection_actions_enabled(False)
        img = self.pdf.render_page(self.current_index, self.zoom)
        objects = self.pdf.get_objects(self.current_index)
        self.page_view.set_page(img, objects, self.zoom)
        self.statusBar().showMessage(
            f"Página {self.current_index + 1}/{self.pdf.page_count} — Zoom {int(self.zoom * 100)}%"
        )

    def _refresh_thumbnails(self):
        if not self.pdf.doc:
            self.thumb_panel.clear()
            return
        thumbs = [
            QPixmap.fromImage(self.pdf.render_page(i, THUMB_ZOOM))
            for i in range(self.pdf.page_count)
        ]
        self.thumb_panel.populate(thumbs)
        self.thumb_panel.blockSignals(True)
        self.thumb_panel.setCurrentRow(self.current_index)
        self.thumb_panel.blockSignals(False)

    def _refresh_thumb(self, index):
        img = self.pdf.render_page(index, THUMB_ZOOM)
        item = self.thumb_panel.item(index)
        if item:
            item.setIcon(QIcon(QPixmap.fromImage(img)))
