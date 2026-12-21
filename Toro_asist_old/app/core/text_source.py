"""Строки текста страницы: текстовый слой PDF и локальный Tesseract OCR.

Ориентация скана определяется для каждой страницы: изображение распознаётся
под разными углами, выбирается вариант с наибольшим числом осмысленных
русских слов (уверенность OCR для этого не годится: мусор бывает «уверенным»).
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import pymupdf as fitz

from .models import TextLine

WINDOWS_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
GEOMETRY_TOLERANCE = 0.02
SEPARATOR_TOKENS = {"|", "||", "[", "]", "{", "}"}

CYR_WORD = re.compile(r"[А-Яа-яЁё]+")
CYR_VOWELS = set("аеёиоуыэюя")
WORD_STRIP = ".,:;()[]{}«»\"'!?-–—/\\№"
GOOD_SCORE = 250.0        # распознано хорошо — другие углы не пробуем
LOW_SCORE = 60.0          # ниже — страница почти не читается
TEXT_LAYER_MIN_WORDS = 8
TEXT_LAYER_MIN_RATIO = 0.05


def good_words(text: str) -> list[str]:
    """Слова, похожие на настоящие русские: только кириллица, от 4 букв,
    есть и гласные, и согласные, не меньше 3 разных букв."""
    out = []
    for token in text.split():
        word = token.strip(WORD_STRIP)
        if len(word) < 4 or not CYR_WORD.fullmatch(word):
            continue
        lw = word.lower()
        vowels = sum(ch in CYR_VOWELS for ch in lw)
        if 0 < vowels < len(lw) and len(set(lw)) >= 3:
            out.append(word)
    return out


def text_quality(lines: list[TextLine]) -> tuple[int, float]:
    """(число осмысленных слов, их доля среди всех слов)."""
    tokens = sum(len(l.text.split()) for l in lines)
    good = sum(len(good_words(l.text)) for l in lines)
    return good, (good / tokens if tokens else 0.0)


def text_layer_usable(lines: list[TextLine]) -> bool:
    good, ratio = text_quality(lines)
    return good >= TEXT_LAYER_MIN_WORDS and ratio >= TEXT_LAYER_MIN_RATIO


def ocr_score(lines: list[TextLine]) -> float:
    total = 0.0
    for l in lines:
        conf = l.conf if l.conf is not None else 50.0
        total += len("".join(good_words(l.text))) * conf / 100
    return total


def rotated(img, angle: int):
    """Поворот изображения против часовой стрелки на angle градусов."""
    return img if angle % 360 == 0 else img.rotate(angle, expand=True)


def text_layer_lines(page: "fitz.Page") -> list[TextLine]:
    """Строки текстового слоя в координатах страницы, как она видна на экране."""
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
        os.environ.setdefault("OMP_THREAD_LIMIT", "1")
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
        """Изображение страницы, как она видна на экране (вызывать в основном потоке)."""
        from PIL import Image, ImageOps
        pix = page.get_pixmap(dpi=self.dpi, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)

    def recognize(self, img) -> tuple[list[TextLine], int, str]:
        """Распознавание с подбором ориентации (можно вызывать из рабочих потоков).
        Возвращает строки, угол поворота изображения и примечание."""
        # Формы ТОРО альбомные: книжное изображение почти наверняка лежит боком.
        order = [90, 270, 0, 180] if img.height > img.width else [0, 180, 90, 270]
        tried: dict[int, tuple[float, list[TextLine]]] = {}
        osd_asked = False
        while order:
            angle = order.pop(0)
            lines = self._lines(rotated(img, angle))
            score = ocr_score(lines)
            tried[angle] = (score, lines)
            if score >= GOOD_SCORE:
                break
            if self.osd and not osd_asked:
                osd_asked = True
                hint = self._osd_angle(img)
                if hint is not None and hint in order:
                    order.remove(hint)
                    order.insert(0, hint)
        best = max(tried, key=lambda a: tried[a][0])
        score, lines = tried[best]
        notes = []
        if best:
            notes.append(f"изображение повёрнуто на {best}° для распознавания")
        if len(tried) > 1:
            notes.append("ориентация подобрана перебором ("
                         + ", ".join(f"{a}°: {tried[a][0]:.0f}" for a in tried) + ")")
        if score < LOW_SCORE:
            notes.append(f"низкое качество распознавания (оценка {score:.0f})")
        return lines, best, "; ".join(notes)

    def _lines(self, img) -> list[TextLine]:
        data = self._pt.image_to_data(img, lang=self.lang, config=f"--psm {self.psm}",
                                      output_type=self._pt.Output.DICT)
        return group_words(data, img.width, img.height, self.column_gap)

    def _osd_angle(self, img) -> int | None:
        """Подсказка Tesseract OSD в виде угла для rotated(); None — подсказки нет."""
        try:
            osd = self._pt.image_to_osd(img, output_type=self._pt.Output.DICT)
            if float(osd.get("orientation_conf", 0)) < 1.5:
                return None
            return (-int(osd.get("rotate", 0))) % 360
        except Exception:
            return None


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
