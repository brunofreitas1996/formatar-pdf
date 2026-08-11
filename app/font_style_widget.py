from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QWidget,
)

FAMILY_OPTIONS = [
    ("sans", "Sem serifa (Arial/Helvetica)"),
    ("serif", "Com serifa (Times)"),
    ("mono", "Monoespaçada (Courier)"),
]


class FontStyleWidget(QWidget):
    """Controles de fonte/tamanho/cor/negrito/itálico reutilizados nos
    diálogos de edição e inserção de texto."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QColor(0, 0, 0)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(QLabel("Fonte:"))
        self.family_combo = QComboBox()
        for key, label in FAMILY_OPTIONS:
            self.family_combo.addItem(label, key)
        layout.addWidget(self.family_combo)

        layout.addWidget(QLabel("Tamanho:"))
        self.size_spin = QSpinBox()
        self.size_spin.setRange(6, 96)
        self.size_spin.setValue(12)
        layout.addWidget(self.size_spin)

        self.bold_check = QCheckBox("Negrito")
        layout.addWidget(self.bold_check)

        self.italic_check = QCheckBox("Itálico")
        layout.addWidget(self.italic_check)

        self.color_button = QPushButton()
        self.color_button.setFixedWidth(70)
        self.color_button.clicked.connect(self._pick_color)
        layout.addWidget(self.color_button)

        layout.addStretch(1)
        self._update_color_button()

    def _pick_color(self):
        color = QColorDialog.getColor(self._color, self, "Escolher cor do texto")
        if color.isValid():
            self._color = color
            self._update_color_button()

    def _update_color_button(self):
        self.color_button.setStyleSheet(f"background-color: {self._color.name()};")
        self.color_button.setText(self._color.name())

    def set_values(self, family, size, color_rgb, bold, italic):
        index = self.family_combo.findData(family)
        self.family_combo.setCurrentIndex(index if index >= 0 else 0)
        self.size_spin.setValue(round(size))
        self._color = QColor.fromRgbF(*color_rgb)
        self._update_color_button()
        self.bold_check.setChecked(bold)
        self.italic_check.setChecked(italic)

    def values(self):
        family = self.family_combo.currentData()
        size = self.size_spin.value()
        color_rgb = (self._color.redF(), self._color.greenF(), self._color.blueF())
        bold = self.bold_check.isChecked()
        italic = self.italic_check.isChecked()
        return family, size, color_rgb, bold, italic
