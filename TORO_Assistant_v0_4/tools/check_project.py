"""Проверка комплектности и версий файлов TORO Assistant.
Запуск из папки проекта:  python tools\check_project.py"""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXPECT = {
    "app/__init__.py": ([], []),
    "app/core/__init__.py": ([], []),
    "app/core/models.py": (["class TextLine", "geom_ok: bool = True", "class Fact",
                            "draft: bool = False", "def all_issues"],
                           ["from .models", "def text_layer_lines"]),
    "app/core/text_source.py": (["from .models import TextLine", "def _osd_angle",
                                 "def group_words", "osd: bool = True"], ["class TextLine"]),
    "app/core/pdf_backend.py": (["class PdfSource", "def write_pages"], []),
    "app/core/page_analyzer.py": (["if not line.geom_ok", "def analyze_page"], ["class TextLine"]),
    "app/core/segmenter.py": (["by_markers", "def segment"], []),
    "app/core/dictionary.py": (["def load_dictionary"], []),
    "app/core/work_extractor.py": (["def validate_summary", "s.draft = True"], []),
        "app/core/batch.py": (['VERSION = "0.4-iter4"', "extract_summary"], []),
    "app/core/excel_exporter.py": (["def export_batch", "def append_to_registry"], []),
    "app/core/settings.py": (['"dictionary"'], []),
    "app/cli.py": (["export_batch"], []),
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
    for rel in ("config/settings.json", "config/work_dictionary.json"):
        try:
            json.loads((ROOT / rel).read_text(encoding="utf-8-sig"))
            print(f"  OK  {rel}")
        except Exception as exc:
            problems.append(f"{rel}: не читается ({exc})")
    return problems


def check_behaviour() -> list[str]:
    problems = []
    try:
        from app.core.text_source import TesseractOCR
        import app.core.excel_exporter  # noqa: F401
        if "osd" not in inspect.signature(TesseractOCR.__init__).parameters:
            problems.append("TesseractOCR старой версии")
    except Exception as exc:
        return [f"модули не импортируются: {exc!r}"]
    try:
        TesseractOCR().check() and problems.append("Tesseract: " + TesseractOCR().check())
    except Exception as exc:
        print(f"  (Tesseract недоступен: {exc}) — OCR-тесты будут пропущены")
    pdf = ROOT / "tests" / "data" / "NJHJ.pdf"
    if not pdf.exists():
        print("  ВНИМАНИЕ: нет tests\\data\\NJHJ.pdf — интеграционные тесты будут пропущены")
        return problems
    from app.core.pdf_backend import PdfSource
    src = PdfSource(pdf)
    try:
        lines = src.text_lines(0)
        rotation = src.rotation(0)
    finally:
        src.close()
    title = [l for l in lines if "110000162125" in l.text]
    footer = [l for l in lines if l.text.startswith("Стр")]
    print(f"  NJHJ стр.1: поворот={rotation}, строк={len(lines)}")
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
