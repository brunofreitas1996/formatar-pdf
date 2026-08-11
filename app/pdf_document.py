import os
import uuid

import pymupdf as fitz
from PySide6.QtGui import QImage, QPixmap

BASE14_MAP = {
    ("serif", False, False): "tiro",
    ("serif", True, False): "tibo",
    ("serif", False, True): "tiit",
    ("serif", True, True): "tibi",
    ("mono", False, False): "cour",
    ("mono", True, False): "cobo",
    ("mono", False, True): "coit",
    ("mono", True, True): "cobi",
    ("sans", False, False): "helv",
    ("sans", True, False): "hebo",
    ("sans", False, True): "heit",
    ("sans", True, True): "hebi",
}


def _new_id():
    return uuid.uuid4().hex


def base14_font(family, bold, italic):
    return BASE14_MAP[(family, bold, italic)]


def guess_font_style(fontname):
    """Estima família/negrito/itálico a partir do nome de fonte original do PDF,
    usado só na decomposição inicial (a partir daí o objeto guarda os campos
    resolvidos e não precisa mais adivinhar)."""
    name = (fontname or "").lower()
    bold = "bold" in name
    italic = "italic" in name or "oblique" in name
    if any(k in name for k in ("times", "serif", "georgia", "garamond", "minion", "cambria")):
        family = "serif"
    elif any(k in name for k in ("courier", "mono", "consolas")):
        family = "mono"
    else:
        family = "sans"
    return {"family": family, "bold": bold, "italic": italic}


def color_int_to_rgb(color_int):
    r = ((color_int >> 16) & 255) / 255
    g = ((color_int >> 8) & 255) / 255
    b = (color_int & 255) / 255
    return (r, g, b)


def _sample_background(page, rect):
    # Amostra os 4 cantos da caixa (fora dos traços do texto/borda da imagem)
    # para estimar a cor de fundo real antes de apagar, em vez de assumir branco.
    corners = [
        (rect.x0 + 0.4, rect.y0 + 0.4),
        (rect.x1 - 0.4, rect.y0 + 0.4),
        (rect.x0 + 0.4, rect.y1 - 0.4),
        (rect.x1 - 0.4, rect.y1 - 0.4),
    ]
    totals = [0.0, 0.0, 0.0]
    count = 0
    for x, y in corners:
        sample_rect = fitz.Rect(x - 0.4, y - 0.4, x + 0.4, y + 0.4)
        pix = page.get_pixmap(clip=sample_rect, matrix=fitz.Matrix(4, 4), colorspace=fitz.csRGB, alpha=False)
        n = pix.n
        samples = pix.samples
        pixel_count = len(samples) // n
        if pixel_count == 0:
            continue
        for i in range(pixel_count):
            totals[0] += samples[i * n]
            totals[1] += samples[i * n + 1]
            totals[2] += samples[i * n + 2]
        count += pixel_count
    if count == 0:
        return (1, 1, 1)
    return (totals[0] / count / 255, totals[1] / count / 255, totals[2] / count / 255)


def _text_box_size(family, bold, italic, size, text):
    font = fitz.Font(base14_font(family, bold, italic))
    width = font.text_length(text, fontsize=size)
    height = (font.ascender - font.descender) * size
    return width, height


class PDFDocument:
    def __init__(self):
        self.doc = None
        self.path = None
        self._page_ids = []
        self._backdrops = {}
        self._objects = {}
        self._rotations = {}
        self._decomposed = set()

    def open(self, path):
        self.doc = fitz.open(path)
        self.path = path
        self._page_ids = [_new_id() for _ in range(self.doc.page_count)]
        self._backdrops = {}
        self._objects = {}
        self._rotations = {pid: self.doc[i].rotation for i, pid in enumerate(self._page_ids)}
        self._decomposed = set()

    def close(self):
        if self.doc:
            self.doc.close()
        for backdrop in self._backdrops.values():
            backdrop.close()
        self.doc = None
        self.path = None
        self._page_ids = []
        self._backdrops = {}
        self._objects = {}
        self._rotations = {}
        self._decomposed = set()

    @property
    def page_count(self):
        return self.doc.page_count if self.doc else 0

    def page_size(self, index):
        page = self.doc[index]
        return page.rect.width, page.rect.height

    def save(self, path=None):
        target = path or self.path
        if target == self.path:
            # O arquivo de origem está aberto pelo fitz, então não dá para
            # sobrescrever direto: salva num temporário e substitui depois.
            tmp = target + ".tmp"
            self.doc.save(tmp, garbage=4, deflate=True)
            self.doc.close()
            os.replace(tmp, target)
            self.doc = fitz.open(target)
        else:
            self.doc.save(target, garbage=4, deflate=True)
            self.path = target

    def render_page(self, index, zoom):
        page = self.doc[index]
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
        return img.copy()

    # ---------- Decomposição em objetos (texto + imagem) ----------

    def _ensure_decomposed(self, index):
        pid = self._page_ids[index]
        if pid in self._decomposed:
            return
        page = self.doc[index]
        backdrop = fitz.open()
        backdrop.insert_pdf(self.doc, from_page=index, to_page=index)
        bpage = backdrop[0]

        objects = []

        raw = page.get_text("dict")
        for block in raw.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if not span["text"].strip():
                        continue
                    rect = fitz.Rect(span["bbox"])
                    style = guess_font_style(span["font"])
                    objects.append({
                        "id": _new_id(),
                        "type": "text",
                        "bbox": (rect.x0, rect.y0, rect.x1, rect.y1),
                        "text": span["text"],
                        "family": style["family"],
                        "bold": style["bold"],
                        "italic": style["italic"],
                        "size": span["size"],
                        "color": color_int_to_rgb(span["color"]),
                    })
                    pad = fitz.Rect(rect.x0 - 1, rect.y0 - 1, rect.x1 + 1, rect.y1 + 1)
                    bg = _sample_background(page, pad)
                    bpage.add_redact_annot(pad, fill=bg)

        for info in page.get_image_info(xrefs=True):
            xref = info.get("xref", 0)
            if not xref:
                continue
            rect = fitz.Rect(info["bbox"])
            try:
                base = self.doc.extract_image(xref)
            except Exception:
                continue
            mask_bytes = None
            smask = base.get("smask", 0)
            if smask:
                try:
                    mask_bytes = self.doc.extract_image(smask)["image"]
                except Exception:
                    mask_bytes = None
            objects.append({
                "id": _new_id(),
                "type": "image",
                "bbox": (rect.x0, rect.y0, rect.x1, rect.y1),
                "image_bytes": base["image"],
                "mask_bytes": mask_bytes,
            })
            bg = _sample_background(page, rect)
            bpage.add_redact_annot(rect, fill=bg)

        bpage.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_REMOVE,
            graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
            text=fitz.PDF_REDACT_TEXT_REMOVE,
        )

        self._backdrops[pid] = backdrop
        self._objects[pid] = objects
        self._decomposed.add(pid)

    def _draw_text_object(self, page, obj):
        rect = fitz.Rect(obj["bbox"])
        fontname = base14_font(obj["family"], obj["bold"], obj["italic"])
        baseline = fitz.Point(rect.x0, rect.y1 - obj["size"] * 0.15)
        page.insert_text(baseline, obj["text"], fontsize=obj["size"], fontname=fontname, color=obj["color"])

    def _draw_image_object(self, page, obj):
        rect = fitz.Rect(obj["bbox"])
        page.insert_image(rect, stream=obj["image_bytes"], mask=obj.get("mask_bytes"))

    def _draw_objects(self, page, objects):
        for obj in objects:
            if obj["type"] == "text":
                self._draw_text_object(page, obj)
            else:
                self._draw_image_object(page, obj)

    def _regenerate(self, index):
        pid = self._page_ids[index]
        backdrop = self._backdrops[pid]
        self.doc.delete_page(index)
        self.doc.insert_pdf(backdrop, from_page=0, to_page=0, start_at=index)
        page = self.doc[index]
        page.set_rotation(self._rotations.get(pid, 0))
        self._draw_objects(page, self._objects.get(pid, []))
        return page

    def render_preview_excluding(self, index, zoom, exclude_id):
        self._ensure_decomposed(index)
        pid = self._page_ids[index]
        backdrop = self._backdrops[pid]
        scratch = fitz.open()
        scratch.insert_pdf(backdrop, from_page=0, to_page=0)
        page = scratch[0]
        page.set_rotation(self._rotations.get(pid, 0))
        objects = [o for o in self._objects.get(pid, []) if o["id"] != exclude_id]
        self._draw_objects(page, objects)
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
        result = img.copy()
        scratch.close()
        return result

    # ---------- API de objetos ----------

    def get_objects(self, index):
        self._ensure_decomposed(index)
        pid = self._page_ids[index]
        return self._objects[pid]

    def image_pixmap(self, obj):
        """QPixmap pronto (já com transparência composta, se houver máscara)
        para exibir um objeto de imagem na tela de edição."""
        if obj.get("mask_bytes"):
            base_pix = fitz.Pixmap(obj["image_bytes"])
            mask_pix = fitz.Pixmap(obj["mask_bytes"])
            merged = fitz.Pixmap(base_pix, mask_pix)
            fmt = QImage.Format_RGBA8888 if merged.alpha else QImage.Format_RGB888
            img = QImage(merged.samples, merged.width, merged.height, merged.stride, fmt)
            return QPixmap.fromImage(img.copy())
        pixmap = QPixmap()
        pixmap.loadFromData(obj["image_bytes"])
        return pixmap

    def get_object(self, index, obj_id):
        for obj in self.get_objects(index):
            if obj["id"] == obj_id:
                return obj
        return None

    def move_object(self, index, obj_id, new_bbox):
        obj = self.get_object(index, obj_id)
        if obj is None:
            return
        obj["bbox"] = tuple(new_bbox)
        self._regenerate(index)

    def resize_object(self, index, obj_id, new_bbox):
        obj = self.get_object(index, obj_id)
        if obj is None:
            return
        if obj["type"] == "text":
            rect = fitz.Rect(new_bbox)
            font = fitz.Font(base14_font(obj["family"], obj["bold"], obj["italic"]))
            height = max(rect.y1 - rect.y0, 1.0)
            new_size = max(4.0, height / (font.ascender - font.descender))
            obj["size"] = new_size
            width = font.text_length(obj["text"], fontsize=new_size)
            obj["bbox"] = (rect.x0, rect.y0, rect.x0 + width, rect.y0 + height)
        else:
            obj["bbox"] = tuple(new_bbox)
        self._regenerate(index)

    def set_text_object_style(self, index, obj_id, text=None, family=None, size=None,
                               color=None, bold=None, italic=None):
        obj = self.get_object(index, obj_id)
        if obj is None or obj["type"] != "text":
            return
        if text is not None:
            obj["text"] = text
        if family is not None:
            obj["family"] = family
        if size is not None:
            obj["size"] = size
        if color is not None:
            obj["color"] = color
        if bold is not None:
            obj["bold"] = bold
        if italic is not None:
            obj["italic"] = italic
        x0, y0 = obj["bbox"][0], obj["bbox"][1]
        width, height = _text_box_size(obj["family"], obj["bold"], obj["italic"], obj["size"], obj["text"])
        obj["bbox"] = (x0, y0, x0 + width, y0 + height)
        self._regenerate(index)

    def add_text_object(self, index, x, y, text, family="sans", size=12, color=(0, 0, 0),
                         bold=False, italic=False):
        self._ensure_decomposed(index)
        pid = self._page_ids[index]
        width, height = _text_box_size(family, bold, italic, size, text)
        obj = {
            "id": _new_id(),
            "type": "text",
            "bbox": (x, y, x + width, y + height),
            "text": text,
            "family": family,
            "bold": bold,
            "italic": italic,
            "size": size,
            "color": color,
        }
        self._objects[pid].append(obj)
        self._regenerate(index)
        return obj["id"]

    def add_image_object(self, index, x, y, image_path, target_width=150):
        self._ensure_decomposed(index)
        pid = self._page_ids[index]
        with open(image_path, "rb") as f:
            image_bytes = f.read()
        try:
            pix = fitz.Pixmap(image_path)
            w, h = pix.width, pix.height
        except Exception:
            w, h = 1, 1
        target_height = target_width * h / w if w else target_width
        obj = {
            "id": _new_id(),
            "type": "image",
            "bbox": (x, y, x + target_width, y + target_height),
            "image_bytes": image_bytes,
            "mask_bytes": None,
        }
        self._objects[pid].append(obj)
        self._regenerate(index)
        return obj["id"]

    def bring_to_front(self, index, obj_id):
        self._reorder_object(index, obj_id, to_front=True)

    def send_to_back(self, index, obj_id):
        self._reorder_object(index, obj_id, to_front=False)

    def _reorder_object(self, index, obj_id, to_front):
        pid = self._page_ids[index]
        objects = self._objects.get(pid, [])
        for i, obj in enumerate(objects):
            if obj["id"] == obj_id:
                objects.pop(i)
                if to_front:
                    objects.append(obj)
                else:
                    objects.insert(0, obj)
                break
        self._regenerate(index)

    # ---------- Páginas ----------

    def delete_page(self, index):
        pid = self._page_ids.pop(index)
        backdrop = self._backdrops.pop(pid, None)
        if backdrop:
            backdrop.close()
        self._objects.pop(pid, None)
        self._rotations.pop(pid, None)
        self._decomposed.discard(pid)
        self.doc.delete_page(index)

    def rotate_page(self, index, degrees=90):
        pid = self._page_ids[index]
        new_rotation = (self._rotations.get(pid, 0) + degrees) % 360
        self._rotations[pid] = new_rotation
        page = self.doc[index]
        page.set_rotation(new_rotation)

    def reorder(self, order):
        self._page_ids = [self._page_ids[i] for i in order]
        self.doc.select(order)
