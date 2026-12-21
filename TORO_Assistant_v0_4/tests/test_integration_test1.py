"""Регрессия на реальных сканах: Test1.pdf (10 стр., 4 заказа, страницы повёрнуты на 90°,
последняя страница снята с другим разрешением и прямая) и смешанная партия."""
from pathlib import Path

import pikepdf
import pytest
from openpyxl import load_workbook

from app.core.batch import run_batch
from app.core.excel_exporter import MAIN, UNASSIGNED, export_batch
from app.core.settings import load_settings

DATA = Path(__file__).parent / "data"
TEST1, NJHJ = DATA / "Test1.pdf", DATA / "NJHJ.pdf"


def _tesseract_ok():
    try:
        from app.core.text_source import TesseractOCR
        return TesseractOCR().check() is None
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not (TEST1.exists() and NJHJ.exists() and _tesseract_ok()),
                                reason="нужны Test1.pdf, NJHJ.pdf и Tesseract с русским языком")

EXPECTED_TEST1 = [("130000002206", [0, 1, 2, 3, 4]), ("130000002290", [5]),
                  ("140000002258", [6, 7, 8]), ("140000002490", [9])]


def settings():
    s = load_settings(None)
    s["ocr"]["mode"] = "ocr"
    return s


def test_test1_rotated_scans_split_correctly(tmp_path):
    r = run_batch(TEST1, tmp_path / "out", settings())
    assert [(g.order_no, g.page_indices) for g in r.seg.groups] == EXPECTED_TEST1
    assert r.seg.unassigned == [] and r.seg.integrity_issues == []
    # номер ТОРО из «Доп к ТОРО 130000002208» в наименовании не должен стать номером заказа
    assert "130000002208" not in [g.order_no for g in r.seg.groups]
    for g in r.seg.groups:
        assert (r.batch_dir / g.output_file).exists()
        with pikepdf.open(r.batch_dir / g.output_file) as out:
            assert len(out.pages) == len(g.pages)


def test_test1_titles_become_contents_in_cyrillic(tmp_path):
    r = run_batch(TEST1, tmp_path / "out", settings())
    text = {g.order_no: g.summary.text for g in r.seg.groups}
    assert text["130000002290"] == "АВР 23.10.25 Ремонт испарителя Т-20/1"
    assert text["140000002258"] == "АВР. 23.10.2025 АВТ-4 Ремонт КЛ АВМ-3,3"
    assert "ABP" not in text["140000002258"] and "ABM" not in text["140000002258"]


def test_mixed_batch_njhj_plus_test1(tmp_path):
    batch = tmp_path / "batch.pdf"
    with pikepdf.open(NJHJ) as a, pikepdf.open(TEST1) as b, pikepdf.new() as out:
        out.pages.extend(a.pages)
        out.pages.extend(b.pages)
        out.save(batch)
    r = run_batch(batch, tmp_path / "out", settings())
    assert [g.order_no for g in r.seg.groups] == ["110000162125"] + [n for n, _ in EXPECTED_TEST1]
    assert r.seg.unassigned == [] and r.seg.integrity_issues == []
    assert sum(len(g.pages) for g in r.seg.groups) == 13
    path, _ = export_batch(r)
    wb = load_workbook(path)
    ws = wb[MAIN]
    assert [ws.cell(i, 1).value for i in range(2, 7)] == [
        "110000162125", "130000002206", "130000002290", "140000002258", "140000002490"]
    assert all(ws.cell(i, 1).data_type == "s" for i in range(2, 7))
    assert wb[UNASSIGNED].max_row == 1
