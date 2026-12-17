"""Сохранение страниц в отдельные PDF без пересжатия изображений."""
from __future__ import annotations

from pathlib import Path

import pymupdf as fitz


def unique_pdf_path(folder: Path, stem: str) -> Path:
    path = folder / f"{stem}.pdf"
    k = 2
    while path.exists():
        path = folder / f"{stem}_ДУБЛЬ_{k}.pdf"
        k += 1
    return path


def write_pages(src: "fitz.Document", indices: list[int], path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"Перезапись запрещена: {path}")
    if src.name and Path(src.name).resolve() == path.resolve():
        raise ValueError("Попытка записи поверх исходного файла")
    out = fitz.open()
    try:
        for i in indices:
            out.insert_pdf(src, from_page=i, to_page=i)
        out.save(str(path), garbage=3, deflate=True)
    finally:
        out.close()
    with fitz.open(str(path)) as check:
        if check.page_count != len(indices):
            raise RuntimeError(f"В {path.name} {check.page_count} стр. вместо {len(indices)}")
