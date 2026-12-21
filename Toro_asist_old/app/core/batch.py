"""Обработка партии: текст страниц → разбиение → PDF → краткое содержание → отчёт."""
from __future__ import annotations

import hashlib
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

import pymupdf as fitz

from .dictionary import WorkDictionary, load_dictionary
from .models import PageEvidence, SegmentationResult, TextLine, WorkSummary
from .page_analyzer import analyze_page
from .pdf_writer import unique_pdf_path, write_pages
from .segmenter import segment
from .text_source import TesseractOCR, text_layer_lines, text_layer_usable, text_quality
from .work_extractor import extract_summary

VERSION = "0.3.1"
Progress = Callable[[int, int, str], None]


class UserError(Exception):
    """Ошибка, понятная пользователю."""


@dataclass
class BatchResult:
    batch_dir: Path
    seg: SegmentationResult
    evidence: list[PageEvidence]
    log_path: Path
    report_path: Path

    @property
    def review_count(self) -> int:
        return sum(1 for g in self.seg.groups if g.status != "OK")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\s]+', "_", name)[:60] or "partia"


def _make_logger(path: Path) -> logging.Logger:
    log = logging.getLogger(f"toro.{path.parent.name}")
    log.setLevel(logging.INFO)
    log.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S")
    for handler in (logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler()):
        handler.setFormatter(fmt)
        log.addHandler(handler)
    return log


def _close_logger(log: logging.Logger) -> None:
    for handler in list(log.handlers):
        handler.close()
        log.removeHandler(handler)


def run_batch(input_pdf, output_root, settings: dict, progress: Progress | None = None,
              dictionary: WorkDictionary | None = None) -> BatchResult:
    input_pdf = Path(input_pdf).resolve()
    if not input_pdf.is_file():
        raise UserError(f"Файл не найден: {input_pdf}")
    if input_pdf.suffix.lower() != ".pdf":
        raise UserError(f"Это не PDF-файл: {input_pdf.name}")
    mode = settings["ocr"].get("mode", "both")
    if mode not in ("auto", "text", "ocr", "both"):
        raise UserError(f"Неизвестный режим распознавания: {mode}")
    try:
        dictionary = dictionary or load_dictionary(settings.get("dictionary"))
    except Exception as exc:
        raise UserError(f"Не удалось прочитать словарь работ: {exc}") from exc

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_dir = Path(output_root).resolve() / f"{_safe_name(input_pdf.stem)}_{stamp}"
    try:
        batch_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise UserError("Папка результата уже существует. Повторите запуск.") from exc
    log_path = batch_dir / "Журнал_обработки.txt"
    log = _make_logger(log_path)
    try:
        return _run(input_pdf, batch_dir, log_path, settings, mode, dictionary, log, progress)
    finally:
        _close_logger(log)


def _prepare_ocr(cfg: dict, mode: str, log: logging.Logger) -> TesseractOCR | None:
    if mode == "text":
        return None
    try:
        ocr = TesseractOCR(cfg.get("tesseract_cmd", ""), cfg.get("lang", "rus+eng"),
                           int(cfg.get("dpi", 300)), int(cfg.get("psm", 6)),
                           bool(cfg.get("osd", True)), float(cfg.get("column_gap", 0.025)))
        problem = ocr.check()
    except ImportError:
        ocr, problem = None, "не установлен пакет pytesseract"
    if problem:
        if mode == "auto":
            log.warning("OCR недоступен: %s. Работаю только по текстовому слою PDF.", problem)
            return None
        raise UserError(problem)
    log.info("OCR: Tesseract (%s), %s dpi", ocr.cmd or "из PATH", ocr.dpi)
    return ocr


def _read_text_layers(src, mode, page_lines, notes, errors) -> None:
    for i in range(src.page_count):
        page_lines[i], notes[i], errors[i] = [], [], []
        try:
            page = src.load_page(i)
            notes[i].append(f"поворот страницы {page.rotation}°")
            if mode == "ocr":
                continue
            lines = text_layer_lines(page)
            page_lines[i] = lines
            if lines:
                good, _ = text_quality(lines)
                notes[i].append(f"текстовый слой: {good} осмысленных слов"
                                + ("" if lines[0].geom_ok else ", координаты НЕДОСТОВЕРНЫ"))
        except Exception as exc:
            errors[i].append(f"текстовый слой: {exc}")


def _ocr_pages(src, ocr, indices, workers, page_lines, notes, errors, dropped, progress) -> None:
    workers = max(1, workers)
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for start in range(0, len(indices), workers):
            chunk = indices[start:start + workers]
            images = {}
            for i in chunk:
                try:
                    images[i] = ocr.render(src.load_page(i))
                except Exception as exc:
                    errors[i].append(f"OCR (изображение): {exc}")
            futures = {i: pool.submit(ocr.recognize, img) for i, img in images.items()}
            for i, fut in futures.items():
                try:
                    lines, angle, note = fut.result()
                except Exception as exc:
                    errors[i].append(f"OCR: {exc}")
                    continue
                if note:
                    notes[i].append(note)
                layer = page_lines[i]
                if layer and not text_layer_usable(layer):
                    dropped[i] = layer
                    layer = []
                    notes[i].append("текстовый слой сканера искажён — не используется")
                elif layer and angle:
                    for ln in layer:
                        ln.geom_ok = False
                    notes[i].append("положение строк текстового слоя не учитывается "
                                    "(изображение повёрнуто для OCR)")
                page_lines[i] = layer + lines
            done += len(chunk)
            if progress:
                progress(done, len(indices), f"Распознавание: {done} из {len(indices)} стр.")


def _save_raw(raw_dir: Path, i: int, lines: list[TextLine]) -> None:
    for source in sorted({ln.source for ln in lines}):
        rows = []
        for ln in lines:
            if ln.source != source:
                continue
            conf = f" conf={ln.conf:.0f}" if ln.conf is not None else ""
            rows.append(f"[y={ln.y0:.3f} x={ln.x0:.3f}{conf}] {ln.text}")
        (raw_dir / f"стр_{i + 1:03d}_{source}.txt").write_text("\n".join(rows), encoding="utf-8")


def _log_page(log, ev: PageEvidence, notes: list[str]) -> None:
    log.info("стр. %d: номера=%s; Стр.N/M=%s; маркеры шапки=%d; источники=%s%s%s",
             ev.index + 1,
             [f"{c.value}({c.zone},{c.source},замен:{c.substitutions})" for c in ev.numbers] or "-",
             [f"{p.n}/{p.m}" for p in ev.page_infos] or "-",
             len(ev.header_markers), ",".join(ev.sources) or "нет текста",
             f"; {'; '.join(notes)}" if notes else "",
             f"; ОШИБКИ: {ev.errors}" if ev.errors else "")


def _write_outputs(src, seg: SegmentationResult, batch_dir: Path) -> None:
    pdf_dir = batch_dir / "PDF_ТОРО"
    pdf_dir.mkdir()
    for g in seg.groups:
        path = unique_pdf_path(pdf_dir, g.order_no)
        if path.stem != g.order_no:
            g.notes.append(f"файл назван {path.name}: номер повторяется в партии")
        write_pages(src, g.page_indices, path)
        g.output_file = str(path.relative_to(batch_dir))
    if seg.unassigned:
        un_dir = batch_dir / "Нераспознанные_страницы"
        un_dir.mkdir()
        for u in seg.unassigned:
            path = un_dir / f"стр_{u.index + 1:03d}.pdf"
            write_pages(src, [u.index], path)
            u.output_file = str(path.relative_to(batch_dir))
    written = sum(len(g.pages) for g in seg.groups) + len(seg.unassigned)
    if written != src.page_count:
        seg.integrity_issues.append(f"записано {written} стр. из {src.page_count}")


def _run(input_pdf, batch_dir, log_path, settings, mode, d, log, progress) -> BatchResult:
    sha_before = _sha256(input_pdf)
    log.info("TORO Assistant %s", VERSION)
    log.info("Исходный файл: %s (SHA-256 %s)", input_pdf, sha_before)
    ocr = _prepare_ocr(settings["ocr"], mode, log)
    markers = settings["segmentation"].get("header_markers")
    min_markers = int(settings["segmentation"].get("min_header_markers", 3))
    try:
        src = fitz.open(str(input_pdf))
    except Exception as exc:
        raise UserError(f"Не удалось открыть PDF (повреждён или не PDF): {exc}") from exc
    try:
        if src.needs_pass:
            raise UserError("PDF защищён паролем. Снимите защиту и повторите.")
        total = src.page_count
        log.info("Страниц: %d; режим: %s", total, mode)
        raw_dir = batch_dir / "raw_text"
        raw_dir.mkdir()
        page_lines: dict[int, list[TextLine]] = {}
        notes: dict[int, list[str]] = {}
        errors: dict[int, list[str]] = {}
        dropped: dict[int, list[TextLine]] = {}
        _read_text_layers(src, mode, page_lines, notes, errors)
        if ocr is not None:
            need = [i for i in range(total) if mode in ("ocr", "both")
                    or not analyze_page(i, page_lines[i], markers).numbers]
            if need:
                workers = int(settings["ocr"].get("workers", 4))
                log.info("OCR: %d стр., потоков: %d", len(need), workers)
                _ocr_pages(src, ocr, need, workers, page_lines, notes, errors, dropped, progress)
        else:
            for i in range(total):
                if page_lines[i] and not text_layer_usable(page_lines[i]):
                    notes[i].append("текстовый слой, вероятно, искажён (OCR не применялся)")
        evidence = []
        for i in range(total):
            ev = analyze_page(i, page_lines[i], markers)
            ev.errors = errors[i]
            evidence.append(ev)
            _save_raw(raw_dir, i, page_lines[i] + dropped.get(i, []))
            _log_page(log, ev, notes[i])
        seg = segment(evidence, min_markers)
        _write_outputs(src, seg, batch_dir)
    finally:
        src.close()

    min_conf = float(settings["ocr"].get("min_conf_single_source", 75))
    for g in seg.groups:
        try:
            g.summary = extract_summary({i: page_lines[i] for i in g.page_indices}, d, min_conf)
        except Exception as exc:
            log.exception("Ошибка извлечения содержания заказа %s", g.order_no)
            g.summary = WorkSummary(issues=[f"ошибка извлечения содержания: {exc}"], draft=True)

    if _sha256(input_pdf) != sha_before:
        seg.integrity_issues.append("ИСХОДНЫЙ ФАЙЛ ИЗМЕНИЛСЯ во время обработки")

    for g in seg.groups:
        pages = ", ".join(f"{p.index + 1}({p.link.value})" for p in g.pages)
        log.info("ЗАКАЗ %s → %s | стр.: %s", g.order_no, g.status, pages)
        log.info("   содержание: %s", g.summary.text or "—")
        for msg in g.all_issues:
            log.warning("   проверить: %s", msg)
        for msg in g.notes + g.summary.notes:
            log.info("   примечание: %s", msg)
    for u in seg.unassigned:
        log.warning("НЕ ОПРЕДЕЛЕНА стр. %d: %s %s", u.index + 1, u.reason, u.candidates or "")
    for msg in seg.integrity_issues:
        log.error(msg)

    report_path = batch_dir / "report.json"
    report = {
        "version": VERSION,
        "input": str(input_pdf),
        "sha256": sha_before,
        "settings": settings,
        "groups": [dict(asdict(g), status=g.status,
                        pages_1based=[i + 1 for i in g.page_indices]) for g in seg.groups],
        "unassigned": [asdict(u) for u in seg.unassigned],
        "integrity_issues": seg.integrity_issues,
        "pages": [asdict(e) for e in evidence],
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str),
                           encoding="utf-8")
    if progress:
        progress(1, 1, "Готово")
    return BatchResult(batch_dir, seg, evidence, log_path, report_path)
