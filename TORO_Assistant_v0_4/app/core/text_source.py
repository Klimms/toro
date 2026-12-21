"""Строки текста страницы: текстовый слой PDF и локальный Tesseract OCR."""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from .models import TextLine

WINDOWS_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
SEPARATOR_TOKENS = {"|", "||", "[", "]", "{", "}"}
PARAM_HINT = re.compile(r"[=:]\s*\d|\d\s*[=:]")
RARE_LETTER = re.compile(r"(?<![A-Za-zА-Яа-яЁё])[0-9ГIl]\s*=")   # «2=», «Г=» — вероятно искажённые D/L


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

    def render(self, src, index: int):
        """Изображение страницы (вызывать в основном потоке: pdfium не потокобезопасен)."""
        from PIL import ImageOps
        img = src.render(index, self.dpi)
        return ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)

    def recognize(self, img) -> tuple[list[TextLine], str]:
        """Распознавание (можно вызывать из рабочих потоков).

        Поворот определяется всегда: сначала по OSD (на уменьшенной копии), затем
        результат проверяется по числу русских слов. Если текст всё ещё плох —
        перебираются остальные углы. Выбирается угол с лучшим результатом."""
        guess = self._osd_angle(img)
        tried: dict[int, list[TextLine]] = {}
        order = [guess] + [a for a in (0, 90, 270, 180) if a != guess]
        best_angle = guess
        for angle in order:
            tried[angle] = self._lines(img.rotate(angle, expand=True) if angle else img)
            if best_angle not in tried or _score(tried[angle]) > _score(tried[best_angle]):
                best_angle = angle
            if not _poor(tried[best_angle]):
                break
        lines = tried[best_angle]
        lines = lines + self._reread(img.rotate(best_angle, expand=True) if best_angle else img, lines)
        notes = []
        if best_angle:
            notes.append(f"страница распознана с поворотом {best_angle}°")
        if _poor(lines):
            notes.append("низкое качество распознавания страницы")
        return lines, "; ".join(notes)

    def _reread(self, img, lines: list[TextLine]) -> list[TextLine]:
        """Второе, независимое чтение строк с параметрами (D=, L=, P=): строка вырезается,
        увеличивается вдвое и распознаётся как одна строка. Результат — отдельный источник
        «ocr-line»; он только подтверждает или дополняет основное чтение, ничего не подменяя."""
        from PIL import ImageOps
        out: list[TextLine] = []
        w, h = img.size
        for ln in lines:
            if ln.source != "ocr" or not PARAM_HINT.search(ln.text):
                continue
            if ln.conf is not None and ln.conf >= 92 and "=" in ln.text and not RARE_LETTER.search(ln.text):
                continue
            pad = 0.004
            box = (max(0, int((ln.x0 - pad) * w)), max(0, int((ln.y0 - pad) * h)),
                   min(w, int((ln.x1 + pad) * w)), min(h, int((ln.y1 + pad) * h)))
            if box[2] - box[0] < 20 or box[3] - box[1] < 8:
                continue
            crop = ImageOps.autocontrast(img.crop(box).resize(((box[2] - box[0]) * 2, (box[3] - box[1]) * 2)))
            try:
                data = self._pt.image_to_data(crop, lang=self.lang, config="--psm 7",
                                              output_type=self._pt.Output.DICT)
            except Exception:
                continue
            words = [(str(t).strip(), float(c)) for t, c in zip(data["text"], data["conf"])
                     if str(t).strip() and str(t).strip() not in SEPARATOR_TOKENS]
            if not words:
                continue
            confs = [c for _, c in words if c >= 0]
            out.append(TextLine(" ".join(t for t, _ in words), ln.y0, ln.y1, "ocr-line",
                                sum(confs) / len(confs) if confs else None, ln.x0, ln.x1))
        return out

    def _osd_angle(self, img) -> int:
        """Угол для PIL.rotate (против часовой), приводящий страницу в вертикальное положение."""
        if not self.osd:
            return 0
        small = img.copy()
        small.thumbnail((1700, 1700))
        try:
            osd = self._pt.image_to_osd(small, output_type=self._pt.Output.DICT)
            if float(osd.get("orientation_conf", 0)) < 1.0:
                return 0
            return (-int(osd.get("rotate", 0))) % 360
        except Exception:
            return 0

    def _lines(self, img) -> list[TextLine]:
        data = self._pt.image_to_data(img, lang=self.lang, config=f"--psm {self.psm}",
                                      output_type=self._pt.Output.DICT)
        return group_words(data, img.width, img.height, self.column_gap)


def _cyr_words(lines: list[TextLine]) -> int:
    import re
    return sum(len(re.findall(r"[А-Яа-яЁё]{4,}", l.text)) for l in lines)


def _poor(lines: list[TextLine]) -> bool:
    """Мало осмысленного русского текста: страница, скорее всего, повёрнута или нечитаема."""
    return _cyr_words(lines) < 20


def _score(lines: list[TextLine]) -> float:
    return _cyr_words(lines) + 0.01 * sum(len(l.text) * (l.conf or 0) / 100 for l in lines)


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
