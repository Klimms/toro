"""Excel-реестр ТОРО: файл партии и накопительный общий реестр.

Номер ТОРО всегда хранится как текст. Дубликаты не удаляются.
Общий реестр перед изменением копируется в резерв, его структура
проверяется, запись идёт через временный файл с контролем строк.
"""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

MAIN, TECH, FACTS, UNASSIGNED = ("Реестр", "Технические данные", "Доказательства",
                                 "Нераспознанные страницы")
ST_OK, ST_REVIEW, ST_DRAFT = "OK (авто)", "Требует проверки", "Черновик — проверить"
SHEETS = {
    MAIN: (["Номер ТОРО", "Краткое содержание работ", "Статус", "Проверено сотрудником"],
           [16, 90, 24, 22]),
    TECH: (["Номер ТОРО", "Статус", "Страницы исходного PDF", "Кол-во страниц",
            "По форме «Стр. N из M»", "Основания привязки страниц", "Источники текста",
            "Метод содержания", "Замечания (требуют проверки)", "Примечания", "Файл PDF",
            "Исходный документ", "SHA-256 исходного", "Партия", "Дата обработки"],
           [16, 20, 14, 10, 12, 40, 16, 22, 60, 50, 30, 24, 20, 28, 16]),
    FACTS: (["Номер ТОРО", "Параметр", "Значение", "Ед.", "Сверка источников",
             "Стр. исходного PDF", "Источник", "Фрагмент исходного текста",
             "Уверенность OCR", "Примечание"],
            [16, 24, 30, 6, 28, 10, 12, 50, 10, 40]),
    UNASSIGNED: (["Стр. исходного PDF", "Причина", "Найденные номера", "Файл",
                  "Исходный документ", "Партия"],
                 [10, 60, 30, 34, 24, 28]),
}
TEXT_COLUMNS = {MAIN: {1}, TECH: {1, 3}, FACTS: {1, 3}, UNASSIGNED: {3}}
STATUS_COL = {MAIN: 3, TECH: 2, FACTS: 5}
FILLS = {ST_REVIEW: "FFF2CC", ST_DRAFT: "FCE4D6", "расхождение": "FFF2CC"}
UNASSIGNED_FILL = "F8CBAD"
REMARKS_COL = 8          # индекс столбца «Замечания» в строке листа TECH (с 0)
KIND_RU = {"title": "Наименование заказа", "equipment": "Обозначение оборудования",
           "diameter": "Диаметр", "pressure": "Давление", "length": "Длина",
           "tubes": "Количество трубок"}
HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)
WRAP = Alignment(vertical="top", wrap_text=True)


class RegistryError(Exception):
    """Ошибка реестра, понятная пользователю."""


@dataclass
class Rows:
    main: list[list] = field(default_factory=list)
    tech: list[list] = field(default_factory=list)
    facts: list[list] = field(default_factory=list)
    unassigned: list[list] = field(default_factory=list)


@dataclass
class AppendResult:
    path: Path
    added: int
    duplicates: list[str]
    backup: Path | None
    created: bool


def order_status(g) -> str:
    if g.summary is not None and g.summary.draft:
        return ST_DRAFT
    return ST_OK if g.status == "OK" else ST_REVIEW


def build_rows(seg, source: str = "", sha: str = "", batch: str = "", when: str = "") -> Rows:
    rows = Rows()
    for g in seg.groups:
        s = g.summary
        status = order_status(g)
        rows.main.append([g.order_no, s.text if s else "", status, ""])
        links = "; ".join(f"стр. {p.index + 1}: {p.link.value}" for p in g.pages)
        sources = ", ".join(sorted({f.source for f in s.facts})) if s else ""
        rows.tech.append([
            g.order_no, status, ", ".join(str(i + 1) for i in g.page_indices), len(g.pages),
            "/".join(map(str, g.expected_options)) or "не найдено", links, sources,
            s.method if s else "", "\n".join(g.all_issues),
            "\n".join(g.notes + (s.notes if s else [])), g.output_file, source, sha, batch, when])
        for f in (s.facts if s else []):
            rows.facts.append([g.order_no, KIND_RU.get(f.kind, f.kind), f.value, f.unit,
                               f.status, f.page + 1, f.source, f.raw,
                               round(f.conf) if f.conf is not None else "", f.note])
    for u in seg.unassigned:
        rows.unassigned.append([u.index + 1, u.reason, ", ".join(u.candidates),
                                u.output_file, source, batch])
    return rows


def rows_from_result(result) -> Rows:
    try:
        meta = json.loads(Path(result.report_path).read_text(encoding="utf-8"))
    except Exception:
        meta = {}
    return build_rows(result.seg, source=Path(meta.get("input", "")).name,
                      sha=meta.get("sha256", ""), batch=Path(result.batch_dir).name,
                      when=datetime.now().strftime("%d.%m.%Y %H:%M"))


def export_batch(result) -> tuple[Path, Rows]:
    """Реестр только этой партии — новый файл в папке запуска."""
    rows = rows_from_result(result)
    return write_registry(Path(result.batch_dir) / "Реестр_ТОРО.xlsx", rows), rows


def write_registry(path, rows: Rows) -> Path:
    path = Path(path)
    if path.exists():
        raise RegistryError(f"Файл {path} уже существует — перезапись запрещена.")
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = _new_workbook()
    _append_all(wb, rows)
    _save_verified(wb, path, 1 + len(rows.main))
    return path


def append_to_registry(path, rows: Rows, backup_dir=None) -> AppendResult:
    path = Path(path)
    if not path.exists():
        write_registry(path, rows)
        return AppendResult(path, len(rows.main), [], None, True)
    try:
        with open(path, "r+b"):
            pass
    except PermissionError as exc:
        raise RegistryError(f"Файл {path.name} открыт в Excel или защищён от записи. "
                            "Закройте его и повторите. Реестр не изменён.") from exc
    try:
        wb = load_workbook(path)
    except Exception as exc:
        raise RegistryError(f"Не удалось открыть {path.name}: {exc}. Реестр не изменён.") from exc
    for name, (headers, _) in SHEETS.items():
        if name not in wb.sheetnames:
            raise RegistryError(f"В файле {path.name} нет листа «{name}» — это не реестр "
                                "TORO Assistant. Реестр не изменён.")
        actual = [c.value for c in wb[name][1]][:len(headers)]
        if actual != headers:
            raise RegistryError(f"Заголовки листа «{name}» в {path.name} отличаются от "
                                "ожидаемых. Реестр не изменён.")
    ws = wb[MAIN]
    existing: dict[str, int] = {}
    for r in range(2, ws.max_row + 1):
        no = _norm_no(ws.cell(r, 1).value)
        if no:
            existing.setdefault(no, r)
    main = [list(x) for x in rows.main]
    tech = [list(x) for x in rows.tech]
    dups = []
    for m, t in zip(main, tech):
        line = existing.get(m[0])
        if line:
            dups.append(m[0])
            msg = f"номер уже есть в общем реестре (строка {line})"
            t[REMARKS_COL] = f"{t[REMARKS_COL]}\n{msg}" if t[REMARKS_COL] else msg
            if m[2] == ST_OK:
                m[2] = t[1] = ST_REVIEW
    bdir = Path(backup_dir) if backup_dir else path.parent / "backup_реестра"
    bdir.mkdir(parents=True, exist_ok=True)
    backup = _unique(bdir / f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}")
    shutil.copy2(path, backup)
    before = ws.max_row
    _append_all(wb, Rows(main, tech, rows.facts, rows.unassigned))
    _save_verified(wb, path, before + len(main))
    return AppendResult(path, len(main), dups, backup, False)


def _norm_no(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _unique(path: Path) -> Path:
    cand, k = path, 2
    while cand.exists():
        cand = path.with_name(f"{path.stem}_{k}{path.suffix}")
        k += 1
    return cand


def _new_workbook() -> Workbook:
    wb = Workbook()
    wb.remove(wb.active)
    for name, (headers, widths) in SHEETS.items():
        ws = wb.create_sheet(name)
        ws.append(headers)
        for i, (cell, width) in enumerate(zip(ws[1], widths), 1):
            cell.font, cell.fill, cell.alignment = HEADER_FONT, HEADER_FILL, HEADER_ALIGN
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A2"
    return wb


def _set(cell, value) -> None:
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell.value = value
    if isinstance(value, str) and value.startswith("="):
        cell.data_type = "s"            # текст, а не формула


def _append(ws, name: str, data: list[list]) -> None:
    text_cols = TEXT_COLUMNS.get(name, set())
    status_col = STATUS_COL.get(name)
    for values in data:
        r = ws.max_row + 1
        color = UNASSIGNED_FILL if name == UNASSIGNED else (
            FILLS.get(values[status_col - 1]) if status_col else None)
        for c, value in enumerate(values, 1):
            cell = ws.cell(row=r, column=c)
            _set(cell, value)
            if c in text_cols:
                cell.number_format = "@"
            cell.alignment = WRAP
            if color:
                cell.fill = PatternFill("solid", fgColor=color)
    ws.auto_filter.ref = ws.dimensions


def _append_all(wb, rows: Rows) -> None:
    for name, data in ((MAIN, rows.main), (TECH, rows.tech), (FACTS, rows.facts),
                       (UNASSIGNED, rows.unassigned)):
        _append(wb[name], name, data)
    if wb[UNASSIGNED].max_row > 1:
        wb[UNASSIGNED].sheet_properties.tabColor = "C00000"


def _save_verified(wb, path: Path, expected_rows: int) -> None:
    tmp = path.with_name(f"~toro_tmp_{path.name}")
    try:
        wb.save(tmp)
        check = load_workbook(tmp, read_only=True)
        try:
            count = sum(1 for _ in check[MAIN].iter_rows())
        finally:
            check.close()
        if count != expected_rows:
            raise RegistryError(f"проверка записи не прошла: {count} строк вместо "
                                f"{expected_rows}. Реестр не изменён.")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
