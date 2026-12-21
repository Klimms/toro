"""Проверка комплектности и версий файлов TORO Assistant.
Запуск из папки проекта:  python tools\\check_project.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXPECT = {
    "app/__init__.py": ([], []),
    "app/core/__init__.py": ([], []),
    "app/core/models.py": (["class TextLine", "geom_ok: bool = True", "draft: bool = False"],
                           ["from .models"]),
    "app/core/text_source.py": (["from .models import TextLine", "rotation_matrix",
                                 "def recognize", "def text_layer_usable"], ["class TextLine"]),
    "app/core/page_analyzer.py": (["if not line.geom_ok", "def analyze_page"], []),
    "app/core/segmenter.py": (["by_markers", "def segment"], []),
    "app/core/dictionary.py": (["def find_action", "def fix_latin",
                                "def find_header_designations"], []),
    "app/core/work_extractor.py": (["def validate_summary", "s.draft = True", "find_action"], []),
    "app/core/pdf_writer.py": (["def write_pages"], []),
    "app/core/batch.py": (['VERSION = "0.3.1"', "text_layer_usable"], []),
    "app/core/excel_exporter.py": (["def export_batch", "def append_to_registry"], []),
    "app/core/settings.py": (['"dictionary"'], []),
    "app/cli.py": (["export_batch"], []),
    "tools/diagnose_pdf.py": (["def main"], []),
}


def check_files() -> list[str]:
    problems = []
    for rel, (need, forbid) in EXPECT.items():
        path = ROOT / rel
        if not path.exists():
            problems.append(f"{rel}: файл отсутствует")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            problems.append(f"{rel}: файл сохранён не в UTF-8")
            continue
        miss = [s for s in need if s not in text]
        bad = [s for s in forbid if s in text]
        if miss:
            problems.append(f"{rel}: старая или чужая версия — нет {miss}")
        if bad:
            problems.append(f"{rel}: внутри код другого файла — {bad}")
        if not (miss or bad):
            print(f"  OK  {rel}")
    for rel, key in (("config/settings.json", "ocr"),
                     ("config/work_dictionary.json", "header_equipment_patterns")):
        try:
            data = json.loads((ROOT / rel).read_text(encoding="utf-8-sig"))
            if key not in data:
                problems.append(f"{rel}: нет раздела «{key}» (старая версия)")
            else:
                print(f"  OK  {rel}")
        except Exception as exc:
            problems.append(f"{rel}: не читается ({exc})")
    return problems


def check_behaviour() -> list[str]:
    problems = []
    try:
        from app.core.text_source import TesseractOCR, text_layer_lines
        import app.core.excel_exporter  # noqa: F401
        import app.core.work_extractor  # noqa: F401
    except Exception as exc:
        return [f"модули не импортируются: {exc!r}"]
    try:
        msg = TesseractOCR().check()
        print("  Tesseract: OK" if msg is None else f"  Tesseract: {msg}")
    except Exception as exc:
        print(f"  Tesseract недоступен ({exc}) — OCR-тесты будут пропущены")
    pdf = ROOT / "tests" / "data" / "NJHJ.pdf"
    if not pdf.exists():
        print("  ВНИМАНИЕ: нет tests\\data\\NJHJ.pdf — интеграционные тесты будут пропущены")
        return problems
    import pymupdf as fitz
    with fitz.open(str(pdf)) as doc:
        page = doc[0]
        lines = text_layer_lines(page)
    title = [l for l in lines if "110000162125" in l.text]
    footer = [l for l in lines if "Стр. 1 из 3" in l.text]
    print(f"  NJHJ стр.1: поворот={page.rotation}, строк={len(lines)}")
    if not title or title[0].yc >= 0.30:
        problems.append("номер ТОРО на стр. 1 не в верхней зоне")
    if not footer or footer[0].yc <= 0.75:
        problems.append("«Стр. 1 из 3» не в нижней зоне")
    return problems


def main() -> int:
    print("Файлы:")
    problems = check_files()
    print("Поведение:")
    problems += check_behaviour()
    if problems:
        print("\nНАЙДЕНЫ ПРОБЛЕМЫ:")
        for p in problems:
            print("  -", p)
        return 1
    print("\nВсё в порядке, можно запускать pytest.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
