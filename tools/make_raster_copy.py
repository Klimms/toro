"""Создаёт копию PDF, где каждая страница — только картинка (без текстового слоя).
Нужно, чтобы честно проверить OCR. Исходный файл не изменяется.
Запуск: python tools\make_raster_copy.py вход.pdf выход.pdf [dpi]"""
import sys

import pymupdf as fitz

src_path, dst_path = sys.argv[1], sys.argv[2]
dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 200
with fitz.open(src_path) as src, fitz.open() as out:
    for page in src:
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        new = out.new_page(width=page.rect.width, height=page.rect.height)
        new.insert_image(new.rect, pixmap=pix)
    out.save(dst_path, deflate=True)
print("Готово:", dst_path)
