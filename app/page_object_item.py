from PySide6.QtGui import QFont

FAMILY_TO_QFONT = {
    "serif": "Georgia",
    "sans": "Arial",
    "mono": "Consolas",
}

HANDLE_SIZE = 8
CORNERS = ("tl", "tr", "bl", "br")


def build_text_font(family, bold, italic, size_pt):
    """Fonte aproximada só para a prévia interativa na tela — o resultado
    gravado no PDF sempre usa as fontes Base14 do fitz (ver `base14_font`)."""
    font = QFont(FAMILY_TO_QFONT.get(family, "Arial"))
    font.setBold(bold)
    font.setItalic(italic)
    font.setPointSizeF(max(size_pt, 1.0))
    return font
