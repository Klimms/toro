"""Создаёт копию PDF, где каждая страница — только картинка (без текстового слоя).
Нужно, чтобы честно проверить OCR. Исходный файл не изменяется.
Запуск: python tools/make_raster_copy.py вход.pdf выход.pdf [dpi]"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.pdf_backend import PdfSource  # noqa: E402

src_path, dst_path = sys.argv[1], sys.argv[2]
dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 200
src = PdfSource(src_path)
images = []
for i in range(src.page_count):
    images.append(src.render(i, dpi))
src.close()
images[0].save(dst_path, save_all=True, append_images=images[1:], resolution=dpi, format="PDF")
print("Готово:", dst_path)
