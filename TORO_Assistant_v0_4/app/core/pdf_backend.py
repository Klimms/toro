"""Работа с PDF: чтение (pypdfium2) и запись страниц без пересжатия (pikepdf).

Единственное место проекта, которое знает о PDF-библиотеках.
Исходный файл никогда не открывается на запись.
"""
from __future__ import annotations

from pathlib import Path

import pikepdf
import pypdfium2 as pdfium

from .models import TextLine

GEOMETRY_TOLERANCE = 0.02


class PdfPassword(Exception):
    """PDF защищён паролем."""


class PdfSource:
    """Исходный PDF: только чтение."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        try:
            self._doc = pdfium.PdfDocument(str(self.path))
        except pdfium.PdfiumError as exc:
            if "password" in str(exc).lower():
                raise PdfPassword() from exc
            raise
        self.page_count = len(self._doc)

    def close(self) -> None:
        self._doc.close()

    def rotation(self, i: int) -> int:
        return int(self._doc[i].get_rotation()) % 360

    def render(self, i: int, dpi: int = 300):
        """Страница как изображение PIL (RGB), как она видна на экране."""
        page = self._doc[i]
        try:
            return page.render(scale=dpi / 72.0).to_pil().convert("RGB")
        finally:
            page.close()

    def text_lines(self, i: int) -> list[TextLine]:
        """Вспомогательный текстовый слой (у сканов часто неполный и искажённый).
        Координаты — доли страницы, как она видна на экране (с учётом /Rotate).
        Если координаты не лежат внутри страницы, geom_ok=False."""
        page = self._doc[i]
        try:
            tp = page.get_textpage()
            try:
                raw = []
                for k in range(tp.count_rects()):
                    l, b, r, t = tp.get_rect(k)
                    text = tp.get_text_bounded(l, b, r, t).replace("\r", " ").replace("\n", " ").strip()
                    if text:
                        raw.append((text, l, b, r, t))
            finally:
                tp.close()
            if not raw:
                return []
            rot = int(page.get_rotation()) % 360
            x0, y0, x1, y1 = page.get_mediabox()
            W0, H0 = x1 - x0, y1 - y0
            vw, vh = (H0, W0) if rot in (90, 270) else (W0, H0)

            def to_view(x: float, y: float) -> tuple[float, float]:
                x, y = x - x0, H0 - (y - y0)        # начало слева сверху, ось y вниз
                if rot == 90:
                    return H0 - y, x
                if rot == 180:
                    return W0 - x, H0 - y
                if rot == 270:
                    return y, W0 - x
                return x, y

            boxes = []
            for text, l, b, r, t in raw:
                ax, ay = to_view(l, b)
                bx, by = to_view(r, t)
                boxes.append((text, min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))
            tw, th = GEOMETRY_TOLERANCE * vw, GEOMETRY_TOLERANCE * vh
            geom_ok = all(a >= -tw and c <= vw + tw and b >= -th and d <= vh + th
                          for _, a, b, c, d in boxes)
            lines = [TextLine(text, b / vh, d / vh, "text-layer", x0=a / vw, x1=c / vw,
                              geom_ok=geom_ok) for text, a, b, c, d in _merge_words(boxes, vw, vh)]
            lines.sort(key=lambda ln: (ln.y0, ln.x0))
            return lines
        finally:
            page.close()


CELL_GAP = 0.025          # доля ширины страницы: больший промежуток — другая ячейка


def _merge_words(boxes, vw: float, vh: float):
    """Слова (text, x0, y0, x1, y1) → строки: слова одной строки склеиваются,
    большой промежуток начинает новую ячейку."""
    rows: list[list] = []
    for box in sorted(boxes, key=lambda b: (b[2] + b[4]) / 2):
        yc, h = (box[2] + box[4]) / 2, max(box[4] - box[2], 1e-6)
        for row in rows:
            ryc = sum((b[2] + b[4]) / 2 for b in row) / len(row)
            if abs(yc - ryc) <= 0.5 * h:
                row.append(box)
                break
        else:
            rows.append([box])
    out = []
    for row in rows:
        row.sort(key=lambda b: b[1])
        seg = [row[0]]
        for box in row[1:]:
            if box[1] - seg[-1][3] > CELL_GAP * vw:
                out.append(_join(seg))
                seg = []
            seg.append(box)
        out.append(_join(seg))
    return out


def _join(seg):
    return (" ".join(b[0] for b in seg), min(b[1] for b in seg), min(b[2] for b in seg),
            max(b[3] for b in seg), max(b[4] for b in seg))


def unique_pdf_path(folder: Path, stem: str) -> Path:
    path = folder / f"{stem}.pdf"
    k = 2
    while path.exists():
        path = folder / f"{stem}_ДУБЛЬ_{k}.pdf"
        k += 1
    return path


def write_pages(src_path: Path, indices: list[int], path: Path) -> None:
    """Копирует страницы как есть (изображения не пересжимаются) в новый файл."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"Перезапись запрещена: {path}")
    if Path(src_path).resolve() == path.resolve():
        raise ValueError("Попытка записи поверх исходного файла")
    with pikepdf.open(str(src_path)) as src, pikepdf.new() as out:
        for i in indices:
            out.pages.append(src.pages[i])
        out.save(str(path))
    with pikepdf.open(str(path)) as check:
        if len(check.pages) != len(indices):
            raise RuntimeError(f"В {path.name} {len(check.pages)} стр. вместо {len(indices)}")
