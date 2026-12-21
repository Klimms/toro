import hashlib
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from app.core.excel_exporter import (FACTS, MAIN, ST_DRAFT, ST_OK, ST_REVIEW, TECH, UNASSIGNED,
                                     RegistryError, append_to_registry, build_rows,
                                     export_batch, write_registry)
from app.core.models import (Fact, Link, OrderGroup, PageAssignment, SegmentationResult,
                             UnassignedPage, WorkSummary)

DATA = Path(__file__).parent / "data" / "NJHJ.pdf"


def group(no, pages, text="Ремонт 01-Х-1 холодильника", issues=(), draft=False):
    g = OrderGroup(order_no=no, pages=[PageAssignment(i, Link.NUMBER) for i in pages],
                   expected_options=[len(pages)])
    g.summary = WorkSummary(text=text, issues=list(issues), draft=draft, facts=[
        Fact("pressure", "25/40", pages[0], "ocr", "P=25/40", 91.0,
             status="подтверждено двумя источниками")])
    return g


def rows_of(*groups, unassigned=()):
    total = sum(len(g.pages) for g in groups) + len(unassigned)
    return build_rows(SegmentationResult(total, list(groups), list(unassigned)), source="test.pdf")


def column(ws, col):
    return [ws.cell(r, col).value for r in range(2, ws.max_row + 1)]


def test_numbers_are_text_order_and_duplicates_kept(tmp_path):
    rows = rows_of(group("010000162125", [0, 1]), group("110000162126", [2]),
                   group("010000162125", [3]), unassigned=[UnassignedPage(4, "нет шапки")])
    wb = load_workbook(write_registry(tmp_path / "r.xlsx", rows))
    ws = wb[MAIN]
    assert column(ws, 1) == ["010000162125", "110000162126", "010000162125"]
    assert all(ws.cell(r, 1).data_type == "s" and ws.cell(r, 1).number_format == "@"
               for r in range(2, 5))
    assert column(wb[UNASSIGNED], 1) == [5]
    assert column(wb[FACTS], 3) == ["25/40"] * 3


def test_statuses(tmp_path):
    rows = rows_of(group("110000162125", [0]), group("110000162126", [1], issues=["x"]),
                   group("110000162127", [2], issues=["черновик"], draft=True))
    ws = load_workbook(write_registry(tmp_path / "r.xlsx", rows))[MAIN]
    assert column(ws, 3) == [ST_OK, ST_REVIEW, ST_DRAFT]


def test_formula_like_text_stays_text(tmp_path):
    rows = rows_of(group("110000162125", [0], text="=1+1 подозрительный текст"))
    ws = load_workbook(write_registry(tmp_path / "r.xlsx", rows))[MAIN]
    assert ws.cell(2, 2).value == "=1+1 подозрительный текст"
    assert ws.cell(2, 2).data_type != "f"


def test_write_refuses_overwrite(tmp_path):
    path = write_registry(tmp_path / "r.xlsx", rows_of(group("110000162125", [0])))
    with pytest.raises(RegistryError):
        write_registry(path, rows_of(group("110000162126", [0])))


def test_append_backup_and_duplicates(tmp_path):
    reg, bak = tmp_path / "общий.xlsx", tmp_path / "bak"
    rows = rows_of(group("110000162125", [0]), group("110000162126", [1]))
    first = append_to_registry(reg, rows, bak)
    assert first.created and first.added == 2
    second = append_to_registry(reg, rows, bak)
    assert not second.created and second.duplicates == ["110000162125", "110000162126"]
    assert second.backup and second.backup.exists()
    wb = load_workbook(reg)
    assert column(wb[MAIN], 1) == ["110000162125", "110000162126"] * 2
    assert column(wb[MAIN], 3) == [ST_OK, ST_OK, ST_REVIEW, ST_REVIEW]
    assert "уже есть в общем реестре" in wb[TECH].cell(4, 9).value


def test_append_rejects_foreign_file_without_changes(tmp_path):
    reg = tmp_path / "чужой.xlsx"
    wb = Workbook()
    wb.active.append(["Номер", "Работы"])
    wb.save(reg)
    before = hashlib.sha256(reg.read_bytes()).hexdigest()
    with pytest.raises(RegistryError):
        append_to_registry(reg, rows_of(group("110000162125", [0])), tmp_path / "bak")
    assert hashlib.sha256(reg.read_bytes()).hexdigest() == before
    assert not (tmp_path / "bak").exists()


def _tess():
    try:
        from app.core.text_source import TesseractOCR
        return TesseractOCR().check() is None
    except Exception:
        return False


@pytest.mark.skipif(not DATA.exists() or not _tess(), reason="нужны NJHJ.pdf и Tesseract")
def test_njhj_export_from_ocr(tmp_path):
    from app.core.batch import run_batch
    from app.core.settings import load_settings
    s = load_settings(None)
    s["ocr"]["mode"] = "ocr"
    r = run_batch(DATA, tmp_path / "out", s)
    path, _ = export_batch(r)
    ws = load_workbook(path)[MAIN]
    assert ws.cell(2, 1).value == "110000162125"
    assert ws.cell(2, 2).value.startswith("Ремонт 01-Х-1 холодильника")
    assert ws.cell(2, 3).value in (ST_OK, ST_REVIEW)
