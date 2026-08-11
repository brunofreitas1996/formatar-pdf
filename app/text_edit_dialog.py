from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
)

from app.font_style_widget import FontStyleWidget


class TextEditDialog(QDialog):
    """Edita o conteúdo e a formatação de um objeto de texto já existente no PDF."""

    def __init__(self, obj, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Editar texto")
        self.resize(480, 200)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Texto:"))
        self.text_edit = QPlainTextEdit(obj["text"])
        layout.addWidget(self.text_edit)

        layout.addWidget(QLabel("Formatação:"))
        self.style_widget = FontStyleWidget()
        self.style_widget.set_values(
            family=obj["family"],
            size=obj["size"],
            color_rgb=obj["color"],
            bold=obj["bold"],
            italic=obj["italic"],
        )
        layout.addWidget(self.style_widget)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self):
        text = self.text_edit.toPlainText()
        family, size, color_rgb, bold, italic = self.style_widget.values()
        return text, family, size, color_rgb, bold, italic


class AddTextDialog(QDialog):
    """Cria um novo trecho de texto em branco no PDF."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Adicionar texto")
        self.resize(480, 200)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Texto:"))
        self.text_edit = QPlainTextEdit()
        layout.addWidget(self.text_edit)

        layout.addWidget(QLabel("Formatação:"))
        self.style_widget = FontStyleWidget()
        layout.addWidget(self.style_widget)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self):
        text = self.text_edit.toPlainText()
        family, size, color_rgb, bold, italic = self.style_widget.values()
        return text, family, size, color_rgb, bold, italic
