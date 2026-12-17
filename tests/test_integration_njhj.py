import hashlib
from pathlib import Path

import pymupdf as fitz
import pytest

from app.core.batch import run_batch
from app.core.settings import load_settings
from app.core.text_source import text_layer_lines

DATA = Path(__file__).parent / "data" / "NJHJ.pdf"
pytestmark = pytest.mark.skipif(not DATA.exists(), reason="положите NJHJ.pdf в tests/data")
NO = "110000162125"


def _tesseract_ok():
    try:
        from app.core.text_source import TesseractOCR
        return TesseractOCR().check() is None
    except Exception:
        return False


def settings(mode):
    s = load_settings(None)
    s["ocr"]["mode"] = mode
    return s


def build(tmp_path, pages_seq, name):
    path = tmp_path / name
    with fitz.open(DATA) as src, fitz.open() as out:
        for i in pages_seq:
            out.insert_pdf(src, from_page=i, to_page=i)
        out.save(str(path))
    return path


def test_text_layer_geometry_after_rotation():
    with fitz.open(DATA) as doc:
        lines = text_layer_lines(doc[0])
    title = [l for l in lines if NO in l.text]
    footer = [l for l in lines if "Стр. 1 из 3" in l.text]
    assert lines and lines[0].geom_ok
    assert title and title[0].yc < 0.30
    assert footer and footer[0].yc > 0.75


def test_njhj_single_order(tmp_path):
    sha = hashlib.sha256(DATA.read_bytes()).hexdigest()
    r = run_batch(DATA, tmp_path / "out", settings("text"))
    assert [g.order_no for g in r.seg.groups] == [NO]
    g = r.seg.groups[0]
    assert g.page_indices == [0, 1, 2]
    assert r.seg.unassigned == [] and r.seg.integrity_issues == []
    assert g.issues == [], g.issues
    assert g.summary.draft          # без OCR содержание — только черновик
    with fitz.open(DATA) as src, fitz.open(r.batch_dir / g.output_file) as out:
        assert out.page_count == 3
        for i in range(3):
            assert src[i].get_text() == out[i].get_text()
    assert hashlib.sha256(DATA.read_bytes()).hexdigest() == sha


def test_njhj_twice_not_merged(tmp_path):
    pdf = build(tmp_path, [0, 1, 2, 0, 1, 2], "double.pdf")
    r = run_batch(pdf, tmp_path / "out", settings("text"))
    assert [g.page_indices for g in r.seg.groups] == [[0, 1, 2], [3, 4, 5]]
    assert all(g.status == "Требует проверки" for g in r.seg.groups)
    names = sorted(Path(g.output_file).name for g in r.seg.groups)
    assert names == [f"{NO}.pdf", f"{NO}_ДУБЛЬ_2.pdf"]


def test_njhj_missing_middle_page_flagged(tmp_path):
    pdf = build(tmp_path, [0, 2], "missing.pdf")
    r = run_batch(pdf, tmp_path / "out", settings("text"))
    assert r.seg.integrity_issues == []
    assert all(g.status == "Требует проверки" for g in r.seg.groups) or r.seg.unassigned


@pytest.mark.skipif(not _tesseract_ok(), reason="Tesseract не установлен")
def test_njhj_both_mode_summary(tmp_path):
    r = run_batch(DATA, tmp_path / "out", settings("both"))
    g = r.seg.groups[0]
    print("\nИТОГ:", g.summary.text)
    for f in g.summary.facts:
        print(f"  {f.kind}: {f.value} {f.unit} [{f.status}] стр.{f.page + 1} {f.source} «{f.raw}»")
    assert g.order_no == NO and g.page_indices == [0, 1, 2] and g.issues == []
    assert not g.summary.draft
    assert "01-Х-1" in g.summary.text
    assert "28,5" not in g.summary.text
