"""Диагностика распознавания PDF по страницам (ничего не записывает).

Запуск из папки проекта:
  python tools\\diagnose_pdf.py "C:\\путь\\файл.pdf"
  python tools\\diagnose_pdf.py "C:\\путь\\файл.pdf" --pages 1,6,8-9 --all-angles
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf as fitz  # noqa: E402

from app.core.page_analyzer import analyze_page  # noqa: E402
from app.core.settings import load_settings  # noqa: E402
from app.core.text_source import (TesseractOCR, ocr_score, rotated,  # noqa: E402
                                  text_layer_lines, text_layer_usable, text_quality)


def parse_pages(spec: str | None, total: int) -> list[int]:
    if not spec:
        return list(range(total))
    out: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a) - 1, int(b)))
        elif part:
            out.append(int(part) - 1)
    return [i for i in out if 0 <= i < total]


def describe(ev) -> str:
    nums = [f"{c.value}({c.zone},замен:{c.substitutions})" for c in ev.numbers] or ["-"]
    infos = [f"{p.n}/{p.m}" for p in ev.page_infos] or ["-"]
    return (f"номера={', '.join(nums)}; Стр.N/M={', '.join(infos)}; "
            f"маркеры шапки={len(ev.header_markers)}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Диагностика распознавания PDF")
    ap.add_argument("pdf")
    ap.add_argument("--pages", help="например 1,3,5-7 (по умолчанию все)")
    ap.add_argument("--all-angles", action="store_true", help="оценить все 4 угла (медленно)")
    ap.add_argument("--lines", type=int, default=6, help="сколько строк OCR показать")
    args = ap.parse_args()

    cfg = load_settings(ROOT / "config" / "settings.json")["ocr"]
    ocr = None
    try:
        ocr = TesseractOCR(cfg.get("tesseract_cmd", ""), cfg.get("lang", "rus+eng"),
                           int(cfg.get("dpi", 300)), int(cfg.get("psm", 6)),
                           bool(cfg.get("osd", True)), float(cfg.get("column_gap", 0.025)))
        problem = ocr.check()
        if problem:
            print("OCR недоступен:", problem)
            ocr = None
    except Exception as exc:
        print("OCR недоступен:", exc)
        ocr = None

    with fitz.open(args.pdf) as doc:
        for i in parse_pages(args.pages, doc.page_count):
            page = doc[i]
            w, h = page.rect.width, page.rect.height
            print(f"\n=== стр. {i + 1}: /Rotate={page.rotation}, {w:.0f}x{h:.0f} "
                  f"({'альбомная' if w > h else 'книжная'})")
            tl = text_layer_lines(page)
            good, ratio = text_quality(tl)
            print(f"  текстовый слой: строк {len(tl)}, осмысленных слов {good} ({ratio:.0%}) -> "
                  f"{'пригоден' if text_layer_usable(tl) else 'ИСКАЖЁН'}")
            if tl:
                print("   ", describe(analyze_page(i, tl)))
            if ocr is None:
                continue
            img = ocr.render(page)
            if args.all_angles:
                for a in (0, 90, 180, 270):
                    print(f"  угол {a:>3}°: оценка {ocr_score(ocr._lines(rotated(img, a))):.0f}")
                print(f"  OSD предлагает угол: {ocr._osd_angle(img)}")
            lines, angle, note = ocr.recognize(img)
            print(f"  OCR: изображение {img.width}x{img.height}, выбран угол {angle}°, "
                  f"оценка {ocr_score(lines):.0f}")
            if note:
                print("  ", note)
            print("   ", describe(analyze_page(i, lines)))
            for ln in lines[:args.lines]:
                print(f"    [y={ln.yc:.2f}] {ln.text[:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
