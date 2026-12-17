"""Строки текста страницы: текстовый слой PDF и локальный Tesseract OCR."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pymupdf as fitz

from .models import TextLine

WINDOWS_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
GEOMETRY_TOLERANCE = 0.02
SEPARATOR_TOKENS = {"|", "||", "[", "]", "{", "}"}


def text_layer_lines(page: "fitz.Page") -> list[TextLine]:
    """Строки текстового слоя в координатах страницы, как она видна на экране.

    PyMuPDF отдаёт координаты неповёрнутой страницы; при /Rotate они
    пересчитываются. Если текст после пересчёта не лежит внутри страницы,
    геометрия помечается недостоверной (geom_ok=False).
    """
    raw = []
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        for ln in block.get("lines", []):
            text = "".join(s.get("text", "") for s in ln.get("spans", []))
            if text.strip():
                raw.append((text, fitz.Rect(ln["bbox"])))
    if not raw:
        return []
    area = page.rect
    matrix = page.rotation_matrix if page.rotation else fitz.Identity
    rects = [r * matrix for _, r in raw]
    w, h = area.width or 1.0, area.height or 1.0
    tw, th = GEOMETRY_TOLERANCE * w, GEOMETRY_TOLERANCE * h
    geom_ok = all(r.x0 >= area.x0 - tw and r.x1 <= area.x1 + tw and
                  r.y0 >= area.y0 - th and r.y1 <= area.y1 + th for r in rects)
    lines = [TextLine(text, (r.y0 - area.y0) / h, (r.y1 - area.y0) / h, "text-layer",
                      x0=(r.x0 - area.x0) / w, x1=(r.x1 - area.x0) / w, geom_ok=geom_ok)
             for (text, _), r in zip(raw, rects)]
    lines.sort(key=lambda l: (l.y0, l.x0))
    return lines


class TesseractOCR:
    def __init__(self, cmd: str = "", lang: str = "rus+eng", dpi: int = 300, psm: int = 6,
                 osd: bool = True, column_gap: float = 0.025):
        import pytesseract
        os.environ.setdefault("OMP_THREAD_LIMIT", "1")   # параллелим страницы, а не потоки внутри
        self._pt = pytesseract
        resolved = cmd or shutil.which("tesseract") or (
            str(WINDOWS_TESSERACT) if WINDOWS_TESSERACT.exists() else "")
        if resolved:
            pytesseract.pytesseract.tesseract_cmd = resolved
        self.cmd, self.lang, self.dpi, self.psm = resolved, lang, dpi, psm
        self.osd, self.column_gap = osd, column_gap

    def check(self) -> str | None:
        try:
            version = self._pt.get_tesseract_version()
        except Exception as exc:
            return ("Tesseract OCR не найден. Установите его или укажите путь "
                    f"в config/settings.json (ocr.tesseract_cmd). Подробно: {exc}")
        try:
            installed = set(self._pt.get_languages(config=""))
        except Exception:
            return None
        missing = [l for l in self.lang.split("+") if l not in installed]
        if missing:
            return (f"В Tesseract {version} не установлены языки: {', '.join(missing)}. "
                    "Переустановите Tesseract, отметив Russian.")
        return None

    def render(self, page: "fitz.Page"):
        """Изображение страницы (вызывать в основном потоке)."""
        from PIL import Image, ImageOps
        pix = page.get_pixmap(dpi=self.dpi, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)

    def recognize(self, img) -> tuple[list[TextLine], str]:
        """Распознавание (можно вызывать из рабочих потоков)."""
        lines = self._lines(img)
        if not self.osd or not _poor(lines):
            return lines, ""
        rotate = self._osd_rotate(img)
        if not rotate:
            return lines, "низкое качество распознавания, поворот не обнаружен"
        best, note = lines, ""
        for angle in sorted({(-rotate) % 360, rotate % 360}):
            cand = self._lines(img.rotate(angle, expand=True))
            if _score(cand) > _score(best):
                best, note = cand, f"страница распознана с поворотом {angle}° (OSD)"
        return best, note or "OSD предложил поворот, но качество не улучшилось"

    def _lines(self, img) -> list[TextLine]:
        data = self._pt.image_to_data(img, lang=self.lang, config=f"--psm {self.psm}",
                                      output_type=self._pt.Output.DICT)
        return group_words(data, img.width, img.height, self.column_gap)

    def _osd_rotate(self, img) -> int:
        try:
            osd = self._pt.image_to_osd(img, output_type=self._pt.Output.DICT)
            if float(osd.get("orientation_conf", 0)) < 1.0:
                return 0
            return int(osd.get("rotate", 0)) % 360
        except Exception:
            return 0


def _poor(lines: list[TextLine]) -> bool:
    chars = sum(len(l.text) for l in lines)
    confs = [l.conf for l in lines if l.conf is not None]
    return chars < 80 or (bool(confs) and sum(confs) / len(confs) < 50)


def _score(lines: list[TextLine]) -> float:
    return sum(len(l.text) * (l.conf or 0) / 100 for l in lines)


def group_words(data: dict, img_w: int, img_h: int, gap: float) -> list[TextLine]:
    """Слова Tesseract → строки, разрезанные на ячейки по большим промежуткам и «|»."""
    rows: dict[tuple, list] = {}
    for i, word in enumerate(data["text"]):
        word = str(word).strip()
        if not word:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        left, top = int(data["left"][i]), int(data["top"][i])
        right, bottom = left + int(data["width"][i]), top + int(data["height"][i])
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        rows.setdefault(key, []).append((left, top, right, bottom, word, conf))
    gap_px = gap * img_w
    out: list[TextLine] = []
    for words in rows.values():
        words.sort(key=lambda w: w[0])
        seg: list = []
        for w in words:
            if w[4] in SEPARATOR_TOKENS:
                if seg:
                    out.append(_segment_line(seg, img_w, img_h))
                    seg = []
                continue
            if seg and w[0] - seg[-1][2] > gap_px:
                out.append(_segment_line(seg, img_w, img_h))
                seg = []
            seg.append(w)
        if seg:
            out.append(_segment_line(seg, img_w, img_h))
    out.sort(key=lambda l: (l.y0, l.x0))
    return out


def _segment_line(seg: list, img_w: int, img_h: int) -> TextLine:
    confs = [w[5] for w in seg if w[5] >= 0]
    return TextLine(" ".join(w[4] for w in seg),
                    min(w[1] for w in seg) / img_h, max(w[3] for w in seg) / img_h, "ocr",
                    conf=sum(confs) / len(confs) if confs else None,
                    x0=min(w[0] for w in seg) / img_w, x1=max(w[2] for w in seg) / img_w)
