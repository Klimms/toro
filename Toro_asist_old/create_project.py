"""Генератор проекта TORO Assistant (итерация 3).

Запуск:  py create_project.py
Создаёт все файлы проекта в папке, где лежит этот скрипт.
Существующие файлы НЕ перезаписываются: если хоть один уже есть — ничего не делает.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES: dict[str, str] = {}

FILES["app/__init__.py"] = ""
FILES["app/core/__init__.py"] = ""

FILES["requirements.txt"] = r'''
PyMuPDF>=1.24.3,<2
Pillow>=10.0
pytesseract>=0.3.10
openpyxl>=3.1
pytest>=8.0
'''

FILES["install.bat"] = r'''
@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist venv (
  py -m venv venv || python -m venv venv
)
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe tools\check_project.py
pause
'''

FILES["README.md"] = r'''
# TORO Assistant 0.3 (итерация 3)

Локальная обработка партии сканированных заказов ТОРО: разделение большого PDF
на отдельные заказы, извлечение краткого содержания работ, Excel-реестр.
Интернет не используется. Нейросеть в этой версии не применяется.

## Установка (Windows 10)
1. Python 3.11–3.13 (64-bit), отметить «Add python.exe to PATH».
2. Tesseract OCR (UB Mannheim), при установке отметить язык Russian.
3. В папке проекта запустить `install.bat` или в PowerShell:
   `py -m venv venv`
   `.\venv\Scripts\python.exe -m pip install -r requirements.txt`

## Запуск
`.\venv\Scripts\python.exe -m app.cli "C:\путь\партия.pdf"`

Результаты: `output\<имя>_<дата>\` — `PDF_ТОРО\`, `Нераспознанные_страницы\`,
`Реестр_ТОРО.xlsx`, `Журнал_обработки.txt`, `raw_text\`, `report.json`.
Общий накопительный реестр: `output\Реестр_ТОРО_общий.xlsx`
(дополняется только после подтверждения, с резервной копией).

## Статусы
- «OK (авто)» — автоматические проверки противоречий не нашли (это НЕ подтверждение сотрудником).
- «Требует проверки» — найдено противоречие или сомнение.
- «Черновик — проверить» — содержание собрано без наименования заказа или без OCR.

## Принципы
- Номера и границы заказов определяются только правилами, с основанием по каждой странице.
- Сомнительная страница не присоединяется к заказу, а сохраняется отдельно.
- Каждое значение в содержании имеет ссылку на страницу и исходный фрагмент.
- Исходный PDF не изменяется (контроль SHA-256), результаты не перезаписываются.
'''

FILES["config/settings.json"] = r'''
{
  "ocr": {
    "mode": "both",
    "tesseract_cmd": "",
    "lang": "rus+eng",
    "dpi": 300,
    "psm": 6,
    "osd": true,
    "workers": 4,
    "column_gap": 0.025,
    "min_conf_single_source": 75
  },
  "segmentation": {
    "min_header_markers": 3,
    "header_markers": [
      "резервирован", "заказчик", "инвентарн", "срок выполн",
      "категория ремонт", "единица оборуд", "техническое место"
    ]
  },
  "dictionary": "config/work_dictionary.json"
}
'''

FILES["config/work_dictionary.json"] = r'''
{
  "_описание": "Словарь типовых работ TORO Assistant. Редактировать в Блокноте, сохранять в UTF-8. Варианты приводятся только к стандарту ТОГО ЖЕ вида работ: «Ревизия» никогда не станет «Ремонтом».",
  "actions": [
    {"canonical": "Капитальный ремонт", "variants": ["кап. ремонт", "капремонт"]},
    {"canonical": "Текущий ремонт", "variants": ["тек. ремонт"]},
    {"canonical": "Ремонт", "variants": []},
    {"canonical": "Чистка", "variants": []},
    {"canonical": "Очистка", "variants": []},
    {"canonical": "Ревизия", "variants": []},
    {"canonical": "Демонтаж-монтаж", "variants": ["демонтаж и монтаж", "демонтаж/монтаж", "демонтаж - монтаж"]},
    {"canonical": "Монтаж-демонтаж", "variants": ["монтаж и демонтаж", "монтаж/демонтаж", "монтаж - демонтаж"]},
    {"canonical": "Демонтаж", "variants": []},
    {"canonical": "Монтаж", "variants": []},
    {"canonical": "Замена", "variants": []},
    {"canonical": "Дефектация", "variants": []},
    {"canonical": "Диагностика", "variants": []},
    {"canonical": "Внутренний осмотр", "variants": []},
    {"canonical": "Наружный осмотр", "variants": []},
    {"canonical": "Осмотр", "variants": []},
    {"canonical": "Зачистка", "variants": []},
    {"canonical": "Резка", "variants": []},
    {"canonical": "Сборка", "variants": []},
    {"canonical": "Разборка", "variants": []},
    {"canonical": "Гидроиспытание", "variants": ["гидравлическое испытание"]},
    {"canonical": "Опрессовка", "variants": []},
    {"canonical": "Испытание", "variants": []},
    {"canonical": "Изоляция", "variants": []},
    {"canonical": "Окраска", "variants": []},
    {"canonical": "Сварка", "variants": []},
    {"canonical": "Толщинометрия", "variants": []},
    {"canonical": "Отглушение", "variants": []},
    {"canonical": "Установка", "variants": []},
    {"canonical": "Изготовление", "variants": []}
  ],
  "organizational_operations": [
    "производство работ осуществляется"
  ],
  "apply_abbreviations": true,
  "abbreviations": {
    "трубопровода": "тр-да",
    "трубопроводов": "тр-дов"
  },
  "equipment_patterns": [
    "(?<![\\w-])\\d{2}-[ХXхx]-\\d{1,3}[А-ЯЁA-Zа-яёa-z]?(?![\\w-])"
  ],
  "equivalent_letters": {
    "X": "Х", "x": "х", "A": "А", "a": "а", "B": "В", "C": "С", "c": "с",
    "E": "Е", "e": "е", "H": "Н", "K": "К", "k": "к", "M": "М",
    "O": "О", "o": "о", "P": "Р", "p": "р", "T": "Т"
  },
  "parameters": {
    "order": ["diameter", "pressure", "tubes", "length"],
    "diameter_format": "Ф{value}",
    "pressure_format": "Р={value} кгс",
    "tubes_format": "{value}тр",
    "length_format": "L={value}",
    "length_output_unit": "мм",
    "first_separator": " ",
    "separator": ", "
  },
  "title": {
    "label_patterns": ["наименование заказа"],
    "max_printed_length": 40
  }
}
'''

FILES["app/core/models.py"] = r'''
"""Структуры данных TORO Assistant."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Link(str, Enum):
    """Основание, по которому страница отнесена к заказу."""
    HEADER = "шапка заказа"
    NUMBER = "номер ТОРО на странице"
    SEQUENCE = "нумерация страниц"
    INFERRED = "предположение по структуре"


@dataclass
class TextLine:
    text: str
    y0: float               # доли высоты страницы (как она видна на экране)
    y1: float
    source: str             # "text-layer" | "ocr"
    conf: float | None = None
    x0: float = 0.0         # доли ширины страницы
    x1: float = 1.0
    geom_ok: bool = True    # False — координатам нельзя доверять

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class NumberCandidate:
    value: str
    raw: str
    zone: str               # top | middle | bottom | unknown
    substitutions: int
    source: str
    line: str


@dataclass
class PageInfoCandidate:
    n: int
    m: int
    raw: str
    source: str
    ambiguous: bool = False


@dataclass
class PageEvidence:
    index: int
    sources: list[str] = field(default_factory=list)
    numbers: list[NumberCandidate] = field(default_factory=list)
    page_infos: list[PageInfoCandidate] = field(default_factory=list)
    header_markers: list[str] = field(default_factory=list)
    has_order_title: bool = False
    digit_runs: list[str] = field(default_factory=list)
    text_chars: int = 0
    errors: list[str] = field(default_factory=list)

    def values(self, zones: tuple[str, ...]) -> set[str]:
        return {c.value for c in self.numbers if c.zone in zones}

    def contains_number(self, number: str) -> bool:
        return any(number in run for run in self.digit_runs)


@dataclass
class PageAssignment:
    index: int
    link: Link
    note: str = ""


@dataclass
class Fact:
    """Извлечённое значение с доказательством."""
    kind: str               # title, equipment, diameter, pressure, length, tubes
    value: str
    page: int               # индекс страницы исходного PDF (с 0)
    source: str             # ocr | text-layer
    raw: str                # фрагмент как в источнике
    conf: float | None = None
    unit: str = ""
    status: str = ""        # подтверждено двумя источниками | один источник | расхождение
    note: str = ""


@dataclass
class WorkSummary:
    text: str = ""
    title: str = ""
    title_truncated: bool = False
    main_operation: str = ""
    operations: list[str] = field(default_factory=list)
    facts: list[Fact] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    method: str = "правила (без нейросети)"
    draft: bool = False     # черновик: нельзя использовать без проверки


@dataclass
class OrderGroup:
    order_no: str
    pages: list[PageAssignment] = field(default_factory=list)
    expected_options: list[int] = field(default_factory=list)
    number_reads: list[NumberCandidate] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    output_file: str = ""
    summary: WorkSummary | None = None

    @property
    def page_indices(self) -> list[int]:
        return [p.index for p in self.pages]

    @property
    def all_issues(self) -> list[str]:
        return self.issues + (self.summary.issues if self.summary else [])

    @property
    def status(self) -> str:
        return "Требует проверки" if self.all_issues else "OK"


@dataclass
class UnassignedPage:
    index: int
    reason: str
    candidates: list[str] = field(default_factory=list)
    output_file: str = ""


@dataclass
class SegmentationResult:
    total_pages: int
    groups: list[OrderGroup] = field(default_factory=list)
    unassigned: list[UnassignedPage] = field(default_factory=list)
    integrity_issues: list[str] = field(default_factory=list)
'''

FILES["app/core/settings.py"] = r'''
"""Настройки: значения по умолчанию + config/settings.json."""
from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULTS: dict = {
    "ocr": {
        "mode": "both",
        "tesseract_cmd": "",
        "lang": "rus+eng",
        "dpi": 300,
        "psm": 6,
        "osd": True,
        "workers": 4,
        "column_gap": 0.025,
        "min_conf_single_source": 75,
    },
    "segmentation": {
        "min_header_markers": 3,
        "header_markers": [
            "резервирован", "заказчик", "инвентарн", "срок выполн",
            "категория ремонт", "единица оборуд", "техническое место",
        ],
    },
    "dictionary": "config/work_dictionary.json",
}


def _merge(base: dict, extra: dict) -> dict:
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def load_settings(path: Path | None) -> dict:
    settings = copy.deepcopy(DEFAULTS)
    if path and Path(path).is_file():
        with open(path, encoding="utf-8-sig") as f:
            _merge(settings, json.load(f))
    return settings
'''

FILES["app/core/text_source.py"] = r'''
"""Строки текста страницы: текстовый слой PDF и локальный Tesseract OCR."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pymupdf as fitz

from .models import TextLine

WINDOWS_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
GEOMETRY_TOLERANCE = 0.02
SEPARATOR_TOKENS = {"|", "||", "[", "]", "{", "}"}


def text_layer_lines(page: "fitz.Page") -> list[TextLine]:
    """Строки текстового слоя в координатах страницы, как она видна на экране.

    PyMuPDF отдаёт координаты неповёрнутой страницы; при /Rotate они
    пересчитываются. Если текст после пересчёта не лежит внутри страницы,
    геометрия помечается недостоверной (geom_ok=False).
    """
    raw = []
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        for ln in block.get("lines", []):
            text = "".join(s.get("text", "") for s in ln.get("spans", []))
            if text.strip():
                raw.append((text, fitz.Rect(ln["bbox"])))
    if not raw:
        return []
    area = page.rect
    matrix = page.rotation_matrix if page.rotation else fitz.Identity
    rects = [r * matrix for _, r in raw]
    w, h = area.width or 1.0, area.height or 1.0
    tw, th = GEOMETRY_TOLERANCE * w, GEOMETRY_TOLERANCE * h
    geom_ok = all(r.x0 >= area.x0 - tw and r.x1 <= area.x1 + tw and
                  r.y0 >= area.y0 - th and r.y1 <= area.y1 + th for r in rects)
    lines = [TextLine(text, (r.y0 - area.y0) / h, (r.y1 - area.y0) / h, "text-layer",
                      x0=(r.x0 - area.x0) / w, x1=(r.x1 - area.x0) / w, geom_ok=geom_ok)
             for (text, _), r in zip(raw, rects)]
    lines.sort(key=lambda l: (l.y0, l.x0))
    return lines


class TesseractOCR:
    def __init__(self, cmd: str = "", lang: str = "rus+eng", dpi: int = 300, psm: int = 6,
                 osd: bool = True, column_gap: float = 0.025):
        import pytesseract
        os.environ.setdefault("OMP_THREAD_LIMIT", "1")   # параллелим страницы, а не потоки внутри
        self._pt = pytesseract
        resolved = cmd or shutil.which("tesseract") or (
            str(WINDOWS_TESSERACT) if WINDOWS_TESSERACT.exists() else "")
        if resolved:
            pytesseract.pytesseract.tesseract_cmd = resolved
        self.cmd, self.lang, self.dpi, self.psm = resolved, lang, dpi, psm
        self.osd, self.column_gap = osd, column_gap

    def check(self) -> str | None:
        try:
            version = self._pt.get_tesseract_version()
        except Exception as exc:
            return ("Tesseract OCR не найден. Установите его или укажите путь "
                    f"в config/settings.json (ocr.tesseract_cmd). Подробно: {exc}")
        try:
            installed = set(self._pt.get_languages(config=""))
        except Exception:
            return None
        missing = [l for l in self.lang.split("+") if l not in installed]
        if missing:
            return (f"В Tesseract {version} не установлены языки: {', '.join(missing)}. "
                    "Переустановите Tesseract, отметив Russian.")
        return None

    def render(self, page: "fitz.Page"):
        """Изображение страницы (вызывать в основном потоке)."""
        from PIL import Image, ImageOps
        pix = page.get_pixmap(dpi=self.dpi, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)

    def recognize(self, img) -> tuple[list[TextLine], str]:
        """Распознавание (можно вызывать из рабочих потоков)."""
        lines = self._lines(img)
        if not self.osd or not _poor(lines):
            return lines, ""
        rotate = self._osd_rotate(img)
        if not rotate:
            return lines, "низкое качество распознавания, поворот не обнаружен"
        best, note = lines, ""
        for angle in sorted({(-rotate) % 360, rotate % 360}):
            cand = self._lines(img.rotate(angle, expand=True))
            if _score(cand) > _score(best):
                best, note = cand, f"страница распознана с поворотом {angle}° (OSD)"
        return best, note or "OSD предложил поворот, но качество не улучшилось"

    def _lines(self, img) -> list[TextLine]:
        data = self._pt.image_to_data(img, lang=self.lang, config=f"--psm {self.psm}",
                                      output_type=self._pt.Output.DICT)
        return group_words(data, img.width, img.height, self.column_gap)

    def _osd_rotate(self, img) -> int:
        try:
            osd = self._pt.image_to_osd(img, output_type=self._pt.Output.DICT)
            if float(osd.get("orientation_conf", 0)) < 1.0:
                return 0
            return int(osd.get("rotate", 0)) % 360
        except Exception:
            return 0


def _poor(lines: list[TextLine]) -> bool:
    chars = sum(len(l.text) for l in lines)
    confs = [l.conf for l in lines if l.conf is not None]
    return chars < 80 or (bool(confs) and sum(confs) / len(confs) < 50)


def _score(lines: list[TextLine]) -> float:
    return sum(len(l.text) * (l.conf or 0) / 100 for l in lines)


def group_words(data: dict, img_w: int, img_h: int, gap: float) -> list[TextLine]:
    """Слова Tesseract → строки, разрезанные на ячейки по большим промежуткам и «|»."""
    rows: dict[tuple, list] = {}
    for i, word in enumerate(data["text"]):
        word = str(word).strip()
        if not word:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        left, top = int(data["left"][i]), int(data["top"][i])
        right, bottom = left + int(data["width"][i]), top + int(data["height"][i])
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        rows.setdefault(key, []).append((left, top, right, bottom, word, conf))
    gap_px = gap * img_w
    out: list[TextLine] = []
    for words in rows.values():
        words.sort(key=lambda w: w[0])
        seg: list = []
        for w in words:
            if w[4] in SEPARATOR_TOKENS:
                if seg:
                    out.append(_segment_line(seg, img_w, img_h))
                    seg = []
                continue
            if seg and w[0] - seg[-1][2] > gap_px:
                out.append(_segment_line(seg, img_w, img_h))
                seg = []
            seg.append(w)
        if seg:
            out.append(_segment_line(seg, img_w, img_h))
    out.sort(key=lambda l: (l.y0, l.x0))
    return out


def _segment_line(seg: list, img_w: int, img_h: int) -> TextLine:
    confs = [w[5] for w in seg if w[5] >= 0]
    return TextLine(" ".join(w[4] for w in seg),
                    min(w[1] for w in seg) / img_h, max(w[3] for w in seg) / img_h, "ocr",
                    conf=sum(confs) / len(confs) if confs else None,
                    x0=min(w[0] for w in seg) / img_w, x1=max(w[2] for w in seg) / img_w)
'''

FILES["app/core/page_analyzer.py"] = r'''
"""Признаки страницы: номер ТОРО, «Стр. N из M», маркеры шапки.

Принцип: лучше НЕ найти номер, чем найти неправильный.
Номер ищется только рядом с заголовком «Заказ ТОРО», ровно 12 цифр,
с жёсткими границами (соседние цифры не приклеиваются).
"""
from __future__ import annotations

import re

from .models import NumberCandidate, PageEvidence, PageInfoCandidate, TextLine

# Буквы, которые OCR выдаёт вместо цифр. Замена применяется ТОЛЬКО внутри
# кандидата на номер ТОРО; тексты работ этим правилом не изменяются.
_LOOKALIKE = "OoОоЗзlI|Іі"
_D = "0-9" + _LOOKALIKE
DIGIT_MAP = str.maketrans({
    "O": "0", "o": "0", "О": "0", "о": "0",
    "З": "3", "з": "3",
    "l": "1", "I": "1", "|": "1", "І": "1", "і": "1",
})

NUMBER_RE = re.compile(rf"(?<![0-9])([0-9](?: ?[{_D}]){{10}} ?[0-9])(?![0-9])")
TITLE_RE = re.compile(r"[аa][кk][аa][зz3]\s{0,3}[тt]\s*[оo0]\s*[рp]\s*[оo0]", re.IGNORECASE)
PAGE_RE = re.compile(
    r"(?:[сc]\s?[тt]\s?[рp]|страниц[аa])\s*[.,]?\s*(\d{1,2})\s*(?:из|/)\s*(\d{1,2})",
    re.IGNORECASE)
GLUED_RE = re.compile(rf"\s?[{_D}]")

MIN_REAL_DIGITS = 9
NEIGHBOUR_GAP = 0.03
TOP_LIMIT, BOTTOM_LIMIT = 0.30, 0.75
DEFAULT_HEADER_MARKERS = ["резервирован", "заказчик", "инвентарн", "срок выполн",
                          "категория ремонт", "единица оборуд", "техническое место"]


def zone_of(line: TextLine) -> str:
    """Зона строки на странице. Недостоверные координаты → 'unknown'."""
    if not line.geom_ok:
        return "unknown"
    if line.yc < TOP_LIMIT:
        return "top"
    if line.yc > BOTTOM_LIMIT:
        return "bottom"
    return "middle"


def _numbers_in(text: str, line: TextLine, zone: str) -> list[NumberCandidate]:
    out = []
    for m in NUMBER_RE.finditer(text):
        raw = m.group(1)
        compact = raw.replace(" ", "")
        subs = sum(ch in _LOOKALIKE for ch in compact)
        if len(compact) - subs < MIN_REAL_DIGITS:
            continue
        out.append(NumberCandidate(compact.translate(DIGIT_MAP), raw, zone, subs,
                                   line.source, line.text.strip()[:200]))
    return out


def _page_infos(line: TextLine) -> list[PageInfoCandidate]:
    out = []
    for m in PAGE_RE.finditer(line.text):
        n, total_str = int(m.group(1)), m.group(2)
        glued = GLUED_RE.match(line.text, m.end()) is not None
        options = [int(total_str)]
        if glued and len(total_str) == 2:      # «из 31 10000…» → 3 или 31
            options.append(int(total_str[0]))
        for total in options:
            if 1 <= n <= total:
                out.append(PageInfoCandidate(n, total, m.group(0), line.source,
                                             ambiguous=len(options) > 1))
    return out


def _neighbours(lines: list[TextLine], i: int):
    base = lines[i]
    for j, other in enumerate(lines):
        if j == i or other.source != base.source:
            continue
        if abs(other.yc - base.yc) <= NEIGHBOUR_GAP or 0 <= other.y0 - base.y1 <= NEIGHBOUR_GAP:
            yield other


def _dedupe(items, key):
    seen, out = set(), []
    for item in items:
        k = key(item)
        if k not in seen:
            seen.add(k)
            out.append(item)
    return out


def analyze_page(index: int, lines: list[TextLine],
                 header_markers: list[str] | None = None) -> PageEvidence:
    markers = header_markers or DEFAULT_HEADER_MARKERS
    ev = PageEvidence(index=index)
    ev.sources = sorted({ln.source for ln in lines})
    ev.text_chars = sum(len(ln.text.strip()) for ln in lines)
    low = re.sub(r"\s+", " ", " ".join(ln.text for ln in lines).lower())
    ev.header_markers = [m for m in markers if m.lower() in low]

    for i, ln in enumerate(lines):
        for title in TITLE_RE.finditer(ln.text):
            ev.has_order_title = True
            zone = zone_of(ln)
            found = _numbers_in(ln.text[title.end():], ln, zone)
            if not found:
                for other in _neighbours(lines, i):
                    found.extend(_numbers_in(other.text, other, zone))
            ev.numbers.extend(found)
        ev.page_infos.extend(_page_infos(ln))
        compact = re.sub(r"\s+", "", ln.text.translate(DIGIT_MAP))
        ev.digit_runs.extend(re.findall(r"\d{12,}", compact))

    ev.numbers = _dedupe(ev.numbers, lambda c: (c.value, c.zone, c.source, c.raw))
    ev.page_infos = _dedupe(ev.page_infos, lambda p: (p.n, p.m, p.source))
    return ev
'''

FILES["app/core/segmenter.py"] = r'''
"""Разбиение страниц на заказы. Только детерминированные правила, без ИИ.

Страница присоединяется к заказу, только если есть основание:
шапка, номер на странице, продолжение нумерации, либо (с пометкой
«требует проверки») свободное место по указанному числу страниц.
При противоречиях страница НЕ присваивается, а уходит в ручную проверку.
"""
from __future__ import annotations

from collections import defaultdict

from .models import (Link, OrderGroup, PageAssignment, PageEvidence,
                     SegmentationResult, UnassignedPage)


class _Segmenter:
    def __init__(self, total: int, min_markers: int):
        self.res = SegmentationResult(total_pages=total)
        self.cur: OrderGroup | None = None
        self.min_markers = min_markers

    def close(self) -> None:
        if self.cur is not None:
            _finalize(self.cur)
            self.res.groups.append(self.cur)
            self.cur = None

    def reject(self, ev: PageEvidence, reason: str, candidates=(), close: bool = True) -> None:
        if close:
            self.close()
        self.res.unassigned.append(UnassignedPage(ev.index, reason, sorted(set(candidates))))

    def start(self, ev: PageEvidence, number: str, link: Link) -> OrderGroup:
        self.close()
        g = OrderGroup(order_no=number)
        g.pages.append(PageAssignment(ev.index, link))
        g.expected_options = sorted({p.m for p in ev.page_infos if p.n == 1})
        g.number_reads.extend(c for c in ev.numbers if c.value == number)
        self.cur = g
        return g

    def feed(self, ev: PageEvidence) -> None:
        p = ev.index + 1
        top = ev.values(("top",))
        lower = ev.values(("middle", "bottom"))
        unknown = ev.values(("unknown",))           # координаты недостоверны
        says_first = any(pi.n == 1 for pi in ev.page_infos)
        says_later = [pi for pi in ev.page_infos if pi.n > 1]
        strong_header = len(ev.header_markers) >= self.min_markers
        looks_first = strong_header or says_first
        by_markers = False
        if not top and strong_header and len(unknown) == 1:
            top, unknown, by_markers = set(unknown), set(), True

        if len(top) > 1:
            self.reject(ev, "в шапке прочитаны разные номера ТОРО (источники расходятся)", top)
            return
        if len(top) == 1:
            number = next(iter(top))
            others = (lower | unknown) - {number}
            if self.cur and number == self.cur.order_no and says_later and not says_first:
                self.continue_(ev, lower | unknown | top)
                return
            g = self.start(ev, number, Link.HEADER)
            if by_markers:
                g.notes.append(f"стр. {p}: положение номера не проверено (координаты текстового "
                               "слоя недостоверны); начало заказа определено по шапке")
            if others:
                g.issues.append(f"стр. {p}: на странице есть другой номер: {', '.join(sorted(others))}")
            if not looks_first:
                g.issues.append(f"стр. {p}: номер вверху найден, но признаки шапки не распознаны")
            if says_later and not says_first:
                g.issues.append(f"стр. {p}: страница с номером в шапке помечена "
                                f"«Стр. {says_later[0].n} из {says_later[0].m}»")
            return
        if looks_first:
            cand = lower | unknown
            if len(cand) == 1:
                g = self.start(ev, next(iter(cand)), Link.NUMBER)
                g.issues.append(f"стр. {p}: похожа на первую страницу заказа, номер в шапке "
                                "не прочитан; взят номер из другой части страницы")
            else:
                self.reject(ev, "похоже на первую страницу заказа, но номер ТОРО не прочитан", cand)
            return
        self.continue_(ev, lower | unknown)

    def continue_(self, ev: PageEvidence, lower: set[str]) -> None:
        p = ev.index + 1
        g = self.cur
        if g is None:
            self.reject(ev, "перед страницей нет начала заказа (шапки)", lower, close=False)
            return
        if len(lower) > 1 or (lower and g.order_no not in lower):
            self.reject(ev, f"на странице номер другого заказа ({', '.join(sorted(lower))}) "
                            "без шапки", lower)
            return
        expected_n = len(g.pages) + 1
        exp = set(g.expected_options)
        seq_ok = [pi for pi in ev.page_infos if pi.n == expected_n and (not exp or pi.m in exp)]
        seq_bad = bool(ev.page_infos) and not seq_ok
        num_ok = g.order_no in lower or ev.contains_number(g.order_no)

        if num_ok:
            link = Link.NUMBER
            if seq_bad:
                g.issues.append(f"стр. {p}: нумерация «{ev.page_infos[0].raw}» не совпадает "
                                f"с ожидаемой «Стр. {expected_n}»")
        elif seq_ok:
            link = Link.SEQUENCE
        elif seq_bad:
            self.reject(ev, f"нумерация «{ev.page_infos[0].raw}» не продолжает "
                            f"заказ {g.order_no}", lower)
            return
        elif exp and len(g.pages) < min(exp):
            link = Link.INFERRED
            g.issues.append(f"стр. {p}: номер и нумерация не прочитаны, страница присоединена "
                            "только по ожидаемому количеству страниц — проверьте")
        else:
            self.reject(ev, "нет признаков принадлежности к заказу "
                            "(номер и нумерация не прочитаны)", lower)
            return

        g.pages.append(PageAssignment(ev.index, link))
        g.number_reads.extend(c for c in ev.numbers if c.value == g.order_no)
        if seq_ok:
            g.expected_options = sorted({pi.m for pi in seq_ok})


def _finalize(g: OrderGroup) -> None:
    count = len(g.pages)
    if g.expected_options:
        if count not in g.expected_options:
            g.issues.append(f"по форме ожидается {'/'.join(map(str, g.expected_options))} стр., "
                            f"в заказе {count} стр.")
        elif len(g.expected_options) > 1:
            g.notes.append(f"количество страниц прочитано неоднозначно: {g.expected_options}")
    else:
        g.notes.append("указание «Стр. N из M» не найдено — количество страниц не сверено")
    clean = any(c.substitutions == 0 for c in g.number_reads)
    if not clean and len(g.number_reads) < 2:
        g.issues.append("номер ТОРО прочитан с заменой похожих символов и не подтверждён повторно")


def segment(pages: list[PageEvidence], min_header_markers: int = 3) -> SegmentationResult:
    s = _Segmenter(len(pages), min_header_markers)
    for ev in pages:
        s.feed(ev)
    s.close()
    res = s.res
    by_no: dict[str, list[OrderGroup]] = defaultdict(list)
    for g in res.groups:
        by_no[g.order_no].append(g)
    for no, items in by_no.items():
        if len(items) > 1:
            for g in items:
                g.issues.append(f"номер {no} встречается в партии {len(items)} раз(а); "
                                "заказы НЕ объединены")
    seen = [i for g in res.groups for i in g.page_indices] + [u.index for u in res.unassigned]
    if sorted(seen) != list(range(len(pages))):
        res.integrity_issues.append("ОШИБКА ЦЕЛОСТНОСТИ: страницы потеряны или учтены дважды")
    return res
'''

FILES["app/core/dictionary.py"] = r'''
"""Словарь типовых работ: данные в config/work_dictionary.json, логика здесь."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = ROOT / "config" / "work_dictionary.json"


def low(text: str) -> str:
    return text.lower().replace("ё", "е")


def _match_case(replacement: str, original: str) -> str:
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement[:1].lower() + replacement[1:]


@dataclass(eq=False)
class Action:
    canonical: str
    variants: list[str] = field(default_factory=list)


@dataclass
class WorkDictionary:
    actions: list[Action]
    organizational: list[str]
    abbreviations: dict[str, str]
    apply_abbreviations: bool
    equipment_patterns: list[re.Pattern]
    equivalent_letters: dict[str, str]
    params: dict
    title: dict

    def match_action(self, text: str) -> tuple[Action, int] | None:
        """Вид работ в НАЧАЛЕ текста (самое длинное совпадение) и длина совпадения."""
        t = low(text.strip())
        best: tuple[Action, int] | None = None
        for action in self.actions:
            for variant in (action.canonical, *action.variants):
                v = low(variant)
                if not v or not t.startswith(v):
                    continue
                if len(t) > len(v) and t[len(v)].isalpha():
                    continue
                if best is None or len(v) > best[1]:
                    best = (action, len(v))
        return best

    def is_organizational(self, text: str) -> bool:
        t = low(text)
        return any(o in t for o in self.organizational)

    def normalize_phrase(self, text: str) -> str:
        """Вариант написания → стандартное название ТОГО ЖЕ вида работ."""
        for action in self.actions:
            for variant in action.variants:
                if low(variant) == low(action.canonical):
                    continue
                pat = re.compile(rf"(?<![\w-]){re.escape(variant)}(?![\w-])", re.IGNORECASE)
                text = pat.sub(lambda m, c=action.canonical: _match_case(c, m.group(0)), text)
        return text

    def abbreviate(self, text: str) -> str:
        if not self.apply_abbreviations:
            return text
        for full, short in self.abbreviations.items():
            pat = re.compile(rf"(?<![\w-]){re.escape(full)}(?![\w-])", re.IGNORECASE)
            text = pat.sub(lambda m, s=short: _match_case(s, m.group(0)), text)
        return text

    def find_designations(self, text: str) -> list[tuple[str, str]]:
        """(как в тексте, нормализованное). Меняются только одинаковые по виду
        латинские/кириллические буквы; цифры и буквы Б/6, З/3 НЕ трогаются."""
        out = []
        for pat in self.equipment_patterns:
            for m in pat.finditer(text):
                raw = m.group(0)
                norm = "".join(self.equivalent_letters.get(ch, ch) for ch in raw).upper()
                out.append((raw, norm))
        return out


def load_dictionary(path: str | Path | None = None) -> WorkDictionary:
    p = Path(path) if path else DEFAULT_PATH
    if not p.is_absolute():
        p = ROOT / p
    with open(p, encoding="utf-8-sig") as f:
        raw = json.load(f)
    return WorkDictionary(
        actions=[Action(a["canonical"], list(a.get("variants", []))) for a in raw.get("actions", [])],
        organizational=[low(x) for x in raw.get("organizational_operations", [])],
        abbreviations=dict(raw.get("abbreviations", {})),
        apply_abbreviations=bool(raw.get("apply_abbreviations", True)),
        equipment_patterns=[re.compile(x) for x in raw.get("equipment_patterns", [])],
        equivalent_letters=dict(raw.get("equivalent_letters", {})),
        params=dict(raw.get("parameters", {})),
        title=dict(raw.get("title", {})),
    )
'''

FILES["app/core/work_extractor.py"] = r'''
"""Краткое содержание работ ПРАВИЛАМИ, с доказательствами (без нейросети).

Каждое значение итоговой строки имеет источник: страницу, вид текста
(OCR / текстовый слой) и исходный фрагмент. Итог проверяется
validate_summary(); та же проверка будет применяться к ответам нейросети.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from .dictionary import Action, WorkDictionary, low
from .models import Fact, TextLine, WorkSummary

LETTER = "A-Za-zА-Яа-яЁё"
NUM = r"\d+(?:[.,]\d+)?"
RE_DIAM = re.compile(rf"(?<![{LETTER}])([DДФ])\s*[=:]?\s*(\d{{1,3}}(?: \d{{3}})+|\d+)(?!\d)")
RE_PRESS = re.compile(rf"(?<![{LETTER}])[РP]\s*[=:]\s*({NUM})(?:\s*([/lI|\\])\s*({NUM}))?")
RE_LEN = re.compile(rf"(?<![{LETTER}])L\s*[=:]\s*({NUM})"
                    rf"(?:\s?(мм|mm|м|m)(?![{LETTER}])|([{LETTER}]{{1,3}}))?")
RE_TUBES = re.compile(r"трубок\D{0,25}?(\d{1,5})", re.IGNORECASE)
RE_NUMBERS = re.compile(NUM)
UNITS = {"м": "м", "m": "м", "мм": "мм", "mm": "мм"}
KIND_RU = {"diameter": "Диаметр", "pressure": "Давление", "length": "Длина",
           "tubes": "Количество трубок"}
CELL_SPLIT = re.compile(r"\s+(?:общий\s+кредитор|\d{1,2}[.,]\d{2}[.,]\d{4})|\s*\|", re.IGNORECASE)
STOP_WORDS = ("заказ сдал", "заказ принял", "изменил:", "распечатал", "итого:")
SOURCE_PRIORITY = ("ocr", "text-layer")


@dataclass
class Param:
    kind: str
    value: str
    raw: str
    unit: str = ""
    note: str = ""


@dataclass
class Operation:
    page: int
    source: str
    action: Action
    first: str
    cells: list[tuple[str, float | None]] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(c for c, _ in self.cells)

    def conf_for(self, fragment: str) -> float | None:
        for cell, conf in self.cells:
            if fragment in cell:
                return conf
        confs = [c for _, c in self.cells if c is not None]
        return min(confs) if confs else None


def _dec(s: str) -> str:
    return s.replace(".", ",")


def _nums(text: str) -> set[str]:
    return {n.replace(".", ",") for n in RE_NUMBERS.findall(text or "")}


def parse_params(text: str) -> list[Param]:
    out: list[Param] = []
    for m in RE_DIAM.finditer(text):
        out.append(Param("diameter", m.group(2).replace(" ", ""), m.group(0)))
    for m in RE_PRESS.finditer(text):
        a, sep, b = m.group(1), m.group(2), m.group(3)
        value = _dec(a) + (f"/{_dec(b)}" if b else "")
        note = f"разделитель «{sep}» прочитан как «/»" if sep and sep != "/" else ""
        out.append(Param("pressure", value, m.group(0), note=note))
    for m in RE_LEN.finditer(text):
        known, junk = m.group(2), m.group(3)
        if known:
            unit, note = UNITS[known.lower()], ""
        elif junk:
            unit, note = "?", f"единица «{junk}» не распознана"
        else:
            unit, note = "", ""
        out.append(Param("length", _dec(m.group(1)), m.group(0), unit, note))
    for m in RE_TUBES.finditer(text):
        out.append(Param("tubes", m.group(1), m.group(0)))
    return out


def _clean(text: str) -> str:
    text = re.sub(rf"^[^0-9{LETTER}]+", "", text)
    text = re.sub(r"[\s|_\-—–.,;:]+$", "", text)
    return text.strip()


def _cell(text: str) -> str:
    return CELL_SPLIT.split(text, 1)[0].strip()


def _strip_opno(text: str) -> str:
    return re.sub(rf"^[^{LETTER}]+", "", text).strip()


def _is_stop(text: str) -> bool:
    t = low(text)
    return any(w in t for w in STOP_WORDS)


def _texts(lines: list[TextLine]) -> tuple[str, str]:
    rows = "\n".join(l.text for l in sorted(lines, key=lambda l: (l.y0, l.x0)))
    cols = "\n".join(l.text for l in sorted(lines, key=lambda l: (round(l.x0 * 25), l.y0)))
    return rows, cols


def find_title(page_lines: dict[int, list[TextLine]], d: WorkDictionary):
    """Строка над подписью «(наименование заказа)»: (текст, стр., источник, строка)."""
    labels = [low(x) for x in d.title.get("label_patterns", ["наименование заказа"])]
    for page in sorted(page_lines):
        lines = [l for l in page_lines[page] if l.geom_ok]
        for src in SOURCE_PRIORITY:
            own = [l for l in lines if l.source == src]
            for lab in own:
                if not any(x in low(lab.text) for x in labels):
                    continue
                above = [l for l in own if l is not lab
                         and l.y1 <= lab.y0 + 0.01 and lab.y0 - l.y1 <= 0.05
                         and max(l.x0, lab.x0) < min(l.x1, lab.x1)
                         and not any(x in low(l.text) for x in labels)]
                if above:
                    best = max(above, key=lambda l: l.y1)
                    text = _clean(best.text)
                    if text:
                        return text, page, src, best
    return None


def find_operations(lines: list[TextLine], page: int, source: str, d: WorkDictionary,
                    exclude: TextLine | None = None) -> list[Operation]:
    own = sorted((l for l in lines if l.source == source and l.geom_ok and l is not exclude),
                 key=lambda l: (l.y0, l.x0))
    starts = []
    for l in own:
        first = _strip_opno(_cell(l.text))
        hit = d.match_action(first) if first else None
        if hit and not d.is_organizational(first):
            starts.append((l, first, hit[0]))
    start_ids = {id(l) for l, _, _ in starts}
    ops = []
    for l, first, action in starts:
        op = Operation(page, source, action, first, [(first, l.conf)])
        prev_y = l.y1
        for m in own:
            if m.y0 <= l.y0 + 0.002 or not (l.x0 - 0.02 <= m.x0 <= l.x0 + 0.06):
                continue
            if id(m) in start_ids or m.y0 - prev_y > 0.05 or _is_stop(m.text):
                break
            cell = _cell(m.text)
            if cell:
                op.cells.append((cell, m.conf))
            prev_y = m.y1
            if len(op.cells) >= 15:
                break
        ops.append(op)
    return ops


def _object_stem(title: str, hit, d: WorkDictionary) -> str:
    rest = title[hit[1]:] if hit else title
    for raw, _ in d.find_designations(rest):
        rest = rest.replace(raw, " ")
    words = re.findall(r"[А-Яа-яЁё]{4,}", rest)
    if not words:
        return ""
    w = low(words[0])
    return w[:max(4, len(w) - 3)]


def choose_main(ops: list[Operation], title: str, d: WorkDictionary) -> Operation | None:
    if not ops:
        return None
    if title:
        hit = d.match_action(title)
        stem = _object_stem(title, hit, d)
        cands = [o for o in ops if stem and stem in low(o.text)]
        same = [o for o in cands if hit and o.action is hit[0]]
        cands = same or cands
    else:
        cands = list(ops)
    if not cands:
        return None
    with_params = [o for o in cands if parse_params(o.text)]
    return (with_params or cands)[0]


def _designation(s: WorkSummary, page_lines, d: WorkDictionary, main: Operation | None):
    title_des = [n for _, n in d.find_designations(s.title)] if s.title else []
    header: list[str] = []
    for p in sorted(page_lines):
        for l in page_lines[p]:
            t = low(l.text)
            if "единица оборуд" in t or "техническое место" in t:
                for _, n in d.find_designations(l.text):
                    header.append(n)
                    if not any(f.kind == "equipment" and f.value == n and f.source == l.source
                               for f in s.facts):
                        s.facts.append(Fact("equipment", n, p, l.source, l.text.strip()[:150], l.conf))
    known = set(title_des) | set(header)
    if main:
        known |= {n for _, n in d.find_designations(main.text)}
    if title_des:
        chosen = title_des[0]
        if header and chosen not in header:
            s.issues.append(f"обозначение в наименовании ({chosen}) не совпадает с шапкой "
                            f"({', '.join(dict.fromkeys(header))})")
    elif header:
        uniq = list(dict.fromkeys(header))
        chosen = uniq[0]
        if len(uniq) > 1:
            s.issues.append(f"в шапке несколько обозначений оборудования: {', '.join(uniq)}")
    else:
        chosen = ""
        s.issues.append("не найдено обозначение оборудования (ни в наименовании, ни в шапке)")
    return chosen, known


def _param_facts(s: WorkSummary, main: Operation, page_lines, min_conf: float) -> dict[str, Fact]:
    by_kind: dict[str, list[Param]] = {}
    for prm in parse_params(main.text):
        by_kind.setdefault(prm.kind, []).append(prm)
    others = [l for l in page_lines.get(main.page, []) if l.source != main.source]
    other_src = sorted({l.source for l in others})
    other_vals: dict[str, set[str]] = {}
    if others:
        rows, cols = _texts(others)
        for prm in parse_params(rows) + parse_params(cols):
            other_vals.setdefault(prm.kind, set()).add(prm.value)
    facts: dict[str, Fact] = {}
    for kind, items in by_kind.items():
        values = list(dict.fromkeys(p.value for p in items))
        if len(values) > 1:
            s.issues.append(f"{KIND_RU[kind]}: в строке работы несколько значений "
                            f"({', '.join(values)}) — выберите вручную")
        prm = items[0]
        f = Fact(kind, prm.value, main.page, main.source, prm.raw, main.conf_for(prm.raw), prm.unit)
        notes = [prm.note] if prm.note else []
        seen = other_vals.get(kind, set())
        if other_src and prm.value in seen:
            f.status = "подтверждено двумя источниками"
        elif seen:
            f.status = "расхождение"
            s.issues.append(f"{KIND_RU[kind]}: {main.source} прочитал «{prm.value}», "
                            f"{', '.join(other_src)} — «{', '.join(sorted(seen))}». "
                            f"Сверьте со сканом стр. {main.page + 1}")
        else:
            f.status = "один источник"
            if f.conf is None or f.conf < min_conf:
                s.issues.append(f"{KIND_RU[kind]} «{prm.value}» прочитан одним источником с низкой "
                                f"или неизвестной уверенностью — сверьте со сканом стр. {main.page + 1}")
            else:
                notes.append(f"один источник, уверенность OCR {f.conf:.0f}")
        f.note = "; ".join(notes)
        facts[kind] = f
        s.facts.append(f)
    return facts


def _length_value(f: Fact, fmt: dict, s: WorkSummary) -> str:
    if f.unit == "м" and fmt.get("length_output_unit") == "мм":
        try:
            v = Decimal(f.value.replace(",", ".")) * 1000
        except InvalidOperation:
            return f.value
        txt = format(v.normalize(), "f")
        if "." in txt:
            txt = txt.rstrip("0").rstrip(".")
        txt = txt.replace(".", ",")
        s.notes.append(f"длина L={f.value} м пересчитана в {txt} мм")
        return txt
    if f.unit == "?":
        s.issues.append(f"длина L={f.value}: единица измерения не распознана — выведено без пересчёта")
    return f.value


def compose(s: WorkSummary, main: Operation | None, designation: str,
            facts: dict[str, Fact], d: WorkDictionary) -> tuple[str, set[str]]:
    allowed: set[str] = set()
    base = ""
    if s.title:
        words = s.title.split()
        if s.title_truncated and len(words) > 1:
            partial, prev = words[-1], words[-2]
            m = None
            if main:
                m = re.search(rf"(?<![{LETTER}]){re.escape(prev)}\s+({re.escape(partial)}[{LETTER}]*)",
                              main.text, re.IGNORECASE)
            if m:
                if m.group(1) != partial:
                    s.notes.append(f"наименование обрезано при печати; «{partial}…» дополнено до "
                                   f"«{m.group(1)}» по строке работы стр. {main.page + 1}")
                words[-1] = m.group(1)
            else:
                s.issues.append(f"наименование, вероятно, обрезано при печати («…{partial}»); "
                                "последнее слово удалено — проверьте формулировку")
                words = words[:-1]
        base = " ".join(words)
        allowed |= _nums(s.title)
    elif main:
        base = re.split(r"[,;]|\s(?=[DДФРPL]\s*[=:])", main.first)[0].strip()
    if not base:
        return "", allowed
    if main:
        allowed |= _nums(main.text)
    if designation and designation not in {n for _, n in d.find_designations(base)}:
        hit = d.match_action(base)
        n = hit[1] if hit else (base.find(" ") if " " in base else len(base))
        base = f"{base[:n]} {designation}{base[n:]}".strip()
        s.notes.append(f"в формулировку добавлено обозначение {designation} из шапки заказа")
    fmt = d.params
    parts = []
    for kind in fmt.get("order", ["diameter", "pressure", "tubes", "length"]):
        f = facts.get(kind)
        if not f:
            continue
        allowed |= _nums(f.value)
        value = _length_value(f, fmt, s) if kind == "length" else f.value
        allowed |= _nums(value)
        if _nums(value) and _nums(value) <= _nums(base):
            continue   # уже есть в наименовании
        parts.append(fmt.get(f"{kind}_format", "{value}").format(value=value))
    text = base
    if parts:
        text += fmt.get("first_separator", " ") + fmt.get("separator", ", ").join(parts)
    text = d.abbreviate(d.normalize_phrase(text))
    return text, allowed


def validate_summary(text: str, allowed_numbers: set[str], known_designations: set[str],
                     d: WorkDictionary, required_action: Action | None = None) -> list[str]:
    """Проверка итоговой строки по исходным данным. Не зависит от того,
    кто строку составил — правила или нейросеть."""
    if not text.strip():
        return ["краткое содержание не сформировано"]
    issues = []
    extra = sorted(_nums(text) - {n.replace(".", ",") for n in allowed_numbers})
    if extra:
        issues.append(f"в тексте есть числа, которых нет в источниках: {', '.join(extra)}")
    for _, n in d.find_designations(text):
        if n not in known_designations:
            issues.append(f"обозначение {n} не найдено в документе")
    if required_action is not None:
        hit = d.match_action(text)
        if hit is None or hit[0] is not required_action:
            issues.append(f"вид работ изменён: в наименовании «{required_action.canonical}»")
    return issues


def extract_summary(page_lines: dict[int, list[TextLine]], d: WorkDictionary,
                    min_conf: float = 75.0) -> WorkSummary:
    s = WorkSummary()
    hit = find_title(page_lines, d)
    title_line = None
    if hit:
        s.title, tpage, tsrc, title_line = hit
        s.title_truncated = len(s.title) >= int(d.title.get("max_printed_length", 40)) - 1
        s.facts.append(Fact("title", s.title, tpage, tsrc, title_line.text.strip(), title_line.conf))
    else:
        s.issues.append("не найдено наименование заказа (строка над подписью «(наименование заказа)»)")

    ops: list[Operation] = []
    for p in sorted(page_lines):
        for src in SOURCE_PRIORITY:
            found = find_operations(page_lines[p], p, src, d, exclude=title_line)
            if found:
                ops.extend(found)
                break
    s.operations = [f"стр. {o.page + 1} [{o.source}]: {o.text[:160]}" for o in ops]
    main = choose_main(ops, s.title, d)
    if main:
        s.main_operation = f"стр. {main.page + 1} [{main.source}]: {main.text}"
    else:
        s.issues.append("не найдена строка основной работы в таблице операций")

    designation, known = _designation(s, page_lines, d, main)
    facts = _param_facts(s, main, page_lines, min_conf) if main else {}
    text, allowed = compose(s, main, designation, facts, d)
    s.text = text
    allowed |= _nums(designation)
    title_hit = d.match_action(s.title) if s.title else None
    s.issues.extend(validate_summary(text, allowed, known, d, title_hit[0] if title_hit else None))
    ocr_used = any(f.source == "ocr" for f in s.facts) or (main is not None and main.source == "ocr")
    if not s.title or not ocr_used:
        s.draft = True
        why = "без наименования заказа" if not s.title else "только по текстовому слою PDF"
        s.issues.append(f"черновик: содержание собрано {why} — сверьте со сканом")
    return s
'''

FILES["app/core/pdf_writer.py"] = r'''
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
'''

FILES["app/core/batch.py"] = r'''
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
from .text_source import TesseractOCR, text_layer_lines
from .work_extractor import extract_summary

VERSION = "0.3-iter3"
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
        if mode == "ocr":
            continue
        try:
            page = src.load_page(i)
            lines = text_layer_lines(page)
            page_lines[i] = lines
            if lines:
                notes[i].append(f"поворот страницы {page.rotation}°; координаты текстового слоя "
                                + ("достоверны" if lines[0].geom_ok else "НЕДОСТОВЕРНЫ"))
        except Exception as exc:
            errors[i].append(f"текстовый слой: {exc}")


def _ocr_pages(src, ocr, indices, workers, page_lines, notes, errors, progress) -> None:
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
                    lines, note = fut.result()
                    page_lines[i] = page_lines[i] + lines
                    if note:
                        notes[i].append(note)
                except Exception as exc:
                    errors[i].append(f"OCR: {exc}")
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
        _read_text_layers(src, mode, page_lines, notes, errors)
        if ocr is not None:
            need = [i for i in range(total) if mode in ("ocr", "both")
                    or not analyze_page(i, page_lines[i], markers).numbers]
            if need:
                workers = int(settings["ocr"].get("workers", 4))
                log.info("OCR: %d стр., потоков: %d", len(need), workers)
                _ocr_pages(src, ocr, need, workers, page_lines, notes, errors, progress)
        evidence = []
        for i in range(total):
            ev = analyze_page(i, page_lines[i], markers)
            ev.errors = errors[i]
            evidence.append(ev)
            _save_raw(raw_dir, i, page_lines[i])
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
'''

FILES["app/core/excel_exporter.py"] = r'''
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
'''

FILES["app/cli.py"] = r'''
"""Командная строка TORO Assistant (до появления GUI)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.core.batch import UserError, run_batch
from app.core.excel_exporter import (RegistryError, append_to_registry, export_batch,
                                     order_status)
from app.core.settings import load_settings

ROOT = Path(__file__).resolve().parents[1]
YES = {"д", "да", "y", "yes", "l"}


def _ask(question: str) -> bool:
    try:
        return input(f"{question} [д/н]: ").strip().lower() in YES
    except EOFError:
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Обработка партии заказов ТОРО (локально)")
    ap.add_argument("pdf", help="исходный многостраничный PDF")
    ap.add_argument("--output", default=str(ROOT / "output"))
    ap.add_argument("--mode", choices=["auto", "text", "ocr", "both"])
    ap.add_argument("--tesseract", help="путь к tesseract.exe")
    ap.add_argument("--config", default=str(ROOT / "config" / "settings.json"))
    ap.add_argument("--registry", help="общий накопительный реестр "
                                       "(по умолчанию output\\Реестр_ТОРО_общий.xlsx)")
    ap.add_argument("--no-registry", action="store_true", help="не трогать общий реестр")
    ap.add_argument("--yes", action="store_true", help="добавить в общий реестр без вопроса")
    args = ap.parse_args(argv)

    settings = load_settings(Path(args.config))
    if args.mode:
        settings["ocr"]["mode"] = args.mode
    if args.tesseract:
        settings["ocr"]["tesseract_cmd"] = args.tesseract
    try:
        r = run_batch(args.pdf, args.output, settings,
                      progress=lambda i, n, msg: print(f"  {msg}", flush=True))
    except UserError as exc:
        print(f"ОШИБКА: {exc}")
        return 1
    try:
        batch_xlsx, rows = export_batch(r)
    except Exception as exc:
        print(f"ОШИБКА: не удалось создать Excel партии: {exc}")
        return 1

    print("\n================ ИТОГ ================")
    counts: dict[str, int] = {}
    for g in r.seg.groups:
        status = order_status(g)
        counts[status] = counts.get(status, 0) + 1
        print(f"[{status}] {g.order_no} (стр. {', '.join(str(i + 1) for i in g.page_indices)})")
        print(f"    {g.summary.text if g.summary and g.summary.text else '— содержание не сформировано'}")
        for msg in g.all_issues:
            print(f"    ! {msg}")
    for u in r.seg.unassigned:
        print(f"[НЕ ОПРЕДЕЛЕНА] стр. {u.index + 1}: {u.reason}")
    stat = "; ".join(f"{k}: {v}" for k, v in counts.items()) or "заказов нет"
    print(f"\nЗаказов: {len(r.seg.groups)} ({stat}); нераспознанных страниц: {len(r.seg.unassigned)}")
    if r.seg.integrity_issues:
        print("ОШИБКИ ЦЕЛОСТНОСТИ:", *r.seg.integrity_issues, sep="\n  ")
    print(f"Результаты партии: {r.batch_dir}")
    print(f"Реестр партии:     {batch_xlsx}")
    print("«OK (авто)» = автоматические проверки противоречий не нашли. "
          "Это не подтверждение сотрудником.")

    if not args.no_registry and rows.main:
        registry = Path(args.registry) if args.registry else Path(args.output) / "Реестр_ТОРО_общий.xlsx"
        if registry.exists() and not args.yes and not _ask(
                f"\nДобавить {len(rows.main)} строк(и) в общий реестр {registry}?"):
            print("Общий реестр не изменён.")
        else:
            try:
                res = append_to_registry(registry, rows)
            except RegistryError as exc:
                print(f"ОШИБКА общего реестра: {exc}")
            else:
                print(f"Общий реестр {'создан' if res.created else 'дополнен'}: "
                      f"{res.path} (+{res.added} строк)")
                if res.backup:
                    print(f"  резервная копия до изменения: {res.backup}")
                if res.duplicates:
                    print(f"  ! уже были в реестре (не удалены, отмечены): {', '.join(res.duplicates)}")
    return 2 if (r.review_count or r.seg.unassigned or r.seg.integrity_issues) else 0


if __name__ == "__main__":
    sys.exit(main())
'''

FILES["tools/make_raster_copy.py"] = r'''
"""Создаёт копию PDF, где каждая страница — только картинка (без текстового слоя).
Нужно, чтобы честно проверить OCR. Исходный файл не изменяется.
Запуск: python tools\make_raster_copy.py вход.pdf выход.pdf [dpi]"""
import sys

import pymupdf as fitz

src_path, dst_path = sys.argv[1], sys.argv[2]
dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 200
with fitz.open(src_path) as src, fitz.open() as out:
    for page in src:
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        new = out.new_page(width=page.rect.width, height=page.rect.height)
        new.insert_image(new.rect, pixmap=pix)
    out.save(dst_path, deflate=True)
print("Готово:", dst_path)
'''

FILES["tools/check_project.py"] = r'''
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
    "app/core/text_source.py": (["from .models import TextLine", "rotation_matrix",
                                 "def group_words", "osd: bool = True"], ["class TextLine"]),
    "app/core/page_analyzer.py": (["if not line.geom_ok", "def analyze_page"], ["class TextLine"]),
    "app/core/segmenter.py": (["by_markers", "def segment"], []),
    "app/core/dictionary.py": (["def load_dictionary"], []),
    "app/core/work_extractor.py": (["def validate_summary", "s.draft = True"], []),
    "app/core/pdf_writer.py": (["def write_pages"], []),
    "app/core/batch.py": (['VERSION = "0.3-iter3"', "extract_summary"], []),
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
        from app.core.text_source import TesseractOCR, text_layer_lines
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
'''

FILES["tests/conftest.py"] = r'''
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
'''

FILES["tests/test_page_analyzer.py"] = r'''
from app.core.models import TextLine
from app.core.page_analyzer import analyze_page


def L(text, y=0.1):
    return TextLine(text, y, y + 0.01, "text-layer")


def test_header_number_and_markers():
    ev = analyze_page(0, [L("Заказ ТОРО № 110000162125", .05), L("Резервирование № 219493"),
                          L("Заказчик (МВЗ) 700003140", .11), L("Категория ремонта:", .12)])
    assert ev.values(("top",)) == {"110000162125"}
    assert len(ev.header_markers) >= 3


def test_garbled_title_from_njhj():
    ev = analyze_page(0, [L("R,l13аказ тоРо Ng 110000162125Резервирование Ng 2'| 9493", .05)])
    assert ev.values(("top",)) == {"110000162125"}
    assert ev.numbers[0].substitutions == 0


def test_footer_number_with_lookalikes():
    ev = analyze_page(2, [L("Заказ ТоРо Jt 1l0000162l25", .95)])
    c = [c for c in ev.numbers if c.value == "110000162125"]
    assert c and c[0].zone == "bottom" and c[0].substitutions == 2


def test_glued_page_total_does_not_create_number():
    ev = analyze_page(1, [L("заказ Торо Jф Стр. 2 из 31 10000l62125", .95)])
    assert ev.numbers == []
    assert {(p.n, p.m) for p in ev.page_infos} == {(2, 3), (2, 31)}
    assert ev.contains_number("110000162125")


def test_number_without_title_is_ignored():
    ev = analyze_page(0, [L("Номенклатура 110000162125 шт", .5)])
    assert ev.numbers == []


def test_simple_page_info():
    ev = analyze_page(0, [L("Стр. 3 из 3", .97)])
    assert [(p.n, p.m) for p in ev.page_infos] == [(3, 3)]


def test_unknown_geometry_zone():
    ev = analyze_page(0, [TextLine("Заказ ТОРО № 110000162125", .05, .06, "text-layer",
                                   geom_ok=False)])
    assert ev.values(("unknown",)) == {"110000162125"}
'''

FILES["tests/test_segmenter.py"] = r'''
from app.core.models import Link, TextLine
from app.core.page_analyzer import analyze_page
from app.core.segmenter import segment

A, B = "110000162125", "110000162126"
HEADER = [("Резервирование № 1", .10), ("Заказчик (МВЗ) 7", .11),
          ("Инвентарный номер: 70", .12), ("Категория ремонта:", .13)]


def page(i, *lines):
    return analyze_page(i, [TextLine(t, y, y + 0.01, "text-layer") for t, y in lines])


def first(i, no, total):
    return page(i, (f"Заказ ТОРО № {no}", .05), *HEADER, (f"Стр. 1 из {total}", .97))


def nxt(i, no, n, total):
    return page(i, (f"Заказ ТОРО № {no}", .96), (f"Стр. {n} из {total}", .97))


def test_two_clean_orders():
    res = segment([first(0, A, 3), nxt(1, A, 2, 3), nxt(2, A, 3, 3), first(3, B, 2), nxt(4, B, 2, 2)])
    assert res.integrity_issues == []
    assert [(g.order_no, g.page_indices, g.status) for g in res.groups] == \
        [(A, [0, 1, 2], "OK"), (B, [3, 4], "OK")]
    assert res.unassigned == []


def test_missing_page_flagged():
    res = segment([first(0, A, 3), nxt(1, A, 3, 3)])
    assert res.groups[0].status == "Требует проверки"


def test_blank_page_inside_order_is_inferred_and_flagged():
    res = segment([first(0, A, 3), page(1), nxt(2, A, 3, 3)])
    g = res.groups[0]
    assert g.page_indices == [0, 1, 2] and g.pages[1].link == Link.INFERRED
    assert g.status == "Требует проверки"


def test_blank_page_after_complete_order_not_attached():
    res = segment([first(0, A, 1), page(1)])
    assert res.groups[0].page_indices == [0] and [u.index for u in res.unassigned] == [1]


def test_page_before_any_header_unassigned():
    res = segment([page(0), first(1, A, 1)])
    assert [u.index for u in res.unassigned] == [0]


def test_foreign_footer_without_header_rejected():
    res = segment([first(0, A, 2), nxt(1, A, 2, 2), nxt(2, B, 2, 2)])
    assert res.groups[0].status == "OK" and [u.index for u in res.unassigned] == [2]


def test_duplicates_not_merged():
    res = segment([first(0, A, 1), first(1, A, 1)])
    assert len(res.groups) == 2 and all(g.status == "Требует проверки" for g in res.groups)


def test_unreadable_first_page_of_next_order():
    unread = page(2, *HEADER, ("Стр. 1 из 2", .97))
    res = segment([first(0, A, 2), nxt(1, A, 2, 2), unread, nxt(3, B, 2, 2)])
    assert res.integrity_issues == []
    assert res.groups[0].page_indices == [0, 1]
    assert [u.index for u in res.unassigned] == [2, 3]


def test_number_with_substitution_needs_confirmation():
    res = segment([page(0, ("Заказ ТОРО № 1l0000162125", .05), *HEADER, ("Стр. 1 из 1", .97))])
    assert res.groups[0].order_no == A and res.groups[0].status == "Требует проверки"


def test_repeated_header_on_next_page_is_continuation():
    p2 = page(1, (f"Заказ ТОРО № {A}", .05), ("Стр. 2 из 2", .97))
    res = segment([first(0, A, 2), p2])
    assert len(res.groups) == 1 and res.groups[0].page_indices == [0, 1]
'''

FILES["tests/test_work_extractor.py"] = r'''
from app.core.dictionary import load_dictionary
from app.core.models import TextLine
from app.core.work_extractor import extract_summary, parse_params, validate_summary

D = load_dictionary()


def ocr(text, y, x0=0.05, x1=0.30, conf=90.0):
    return TextLine(text, y, y + 0.012, "ocr", conf, x0, x1)


def tl(text, y, x0=0.05, x1=0.30):
    return TextLine(text, y, y + 0.010, "text-layer", None, x0, x1)


def params(text):
    return {(p.kind, p.value, p.unit) for p in parse_params(text)}


def njhj_like(text_layer_pressure="Р=25l40кгс/см2 с", with_title=True, with_head=True):
    p0 = [ocr("Заказ ТОРО № 110000162125", 0.075, 0.05, 0.40),
          ocr("Срок выполнения заказа: с 14.04.2026 по 31.08.2026 Единица оборудования "
              "Холодильник 01-Х-1", 0.285, 0.05, 0.90, 88)]
    if with_title:
        p0 += [ocr("Ремонт 01-Х-1 холодильника с плавающей г", 0.145, 0.10, 0.50),
               ocr("(наименование заказа)", 0.165, 0.22, 0.38, 85)]
    p1 = [ocr("60 Ремонт холодильника", 0.270, 0.03, 0.15),
          ocr("Общий кредитор", 0.270, 0.20, 0.27),
          ocr("D=1000,L=6m,P=25/40xre/cm2 с", 0.288)]
    if with_head:
        p1.append(ocr("плавающей головкой с", 0.303))
    p1 += [ocr("выемкой пучка;", 0.318),
           ocr("Колличество пучков - 1;Колличество трубок в пучке - 597шт.", 0.333),
           ocr("Монтаж, Трубопровод", 0.360, 0.03, 0.15),
           tl(f"D= 1 000,L:6лr,{text_layer_pressure}", 0.290)]
    return {0: p0, 1: p1}


def test_params_from_ocr_line():
    assert params("D=1000,L=6m,P=25/40xre/cm2 с") == {
        ("diameter", "1000", ""), ("length", "6", "м"), ("pressure", "25/40", "")}


def test_params_from_garbled_text_layer():
    found = parse_params("D= 1 000,L:6лr,Р=25l40кгс/см2 с")
    assert {(p.kind, p.value, p.unit) for p in found} == {
        ("diameter", "1000", ""), ("length", "6", "?"), ("pressure", "25/40", "")}
    assert any("разделитель" in p.note for p in found if p.kind == "pressure")


def test_decimal_pressure_kept_as_is():
    assert ("pressure", "28,5/4,0", "") in params("Р=28,5/4,0 кгс")


def test_nominal_pressure_and_du_are_not_parameters():
    assert params("Ду250 Ру63 - 2шт, Ду25 Ру63") == set()


def test_length_followed_by_word_has_no_unit():
    assert ("length", "6000", "") in params("L=6000 с выемкой")


def test_tubes():
    assert ("tubes", "597", "") in params("Колличество трубок в пучке - 597шт.")


def test_summary_njhj_like():
    s = extract_summary(njhj_like(), D)
    assert s.text == "Ремонт 01-Х-1 холодильника с плавающей головкой Ф1000, Р=25/40 кгс, 597тр, L=6000"
    assert s.issues == [], s.issues
    assert not s.draft
    status = {f.kind: f.status for f in s.facts}
    assert status["diameter"] == status["pressure"] == "подтверждено двумя источниками"
    assert status["tubes"] == "один источник"


def test_sources_disagree_on_pressure():
    s = extract_summary(njhj_like("Р=28,5/4,0 кгс/см2 с"), D)
    assert any(i.startswith("Давление") for i in s.issues), s.issues
    assert "28,5" not in s.text


def test_without_title_is_draft():
    s = extract_summary(njhj_like(with_title=False), D)
    assert s.text.startswith("Ремонт 01-Х-1 холодильника")
    assert s.draft and any("наименование заказа" in i for i in s.issues)


def test_truncated_title_not_completed_is_flagged():
    s = extract_summary(njhj_like(with_head=False), D)
    assert any("обрезано" in i for i in s.issues)
    assert "плавающей г," not in s.text


def test_validator_rejects_invented_number():
    issues = validate_summary("Ремонт 01-Х-1 холодильника Р=28,5/4,0 кгс",
                              {"01", "1", "25", "40"}, {"01-Х-1"}, D)
    assert any("28,5" in i for i in issues)


def test_validator_rejects_changed_action():
    hit = D.match_action("Ревизия тр-да №33")
    issues = validate_summary("Ремонт тр-да №33", {"33"}, set(), D, required_action=hit[0])
    assert any("вид работ" in i for i in issues)


def test_validator_rejects_unknown_designation():
    assert validate_summary("Ремонт 03-Х-116", {"03", "116"}, {"03-Х-11Б"}, D)


def test_dictionary_normalization_keeps_meaning():
    assert D.normalize_phrase("Демонтаж и монтаж изоляции 03-Х-11А") == "Демонтаж-монтаж изоляции 03-Х-11А"
    assert D.abbreviate("Ревизия трубопровода №33") == "Ревизия тр-да №33"
    assert D.match_action("Ревизия трубопровода")[0].canonical == "Ревизия"


def test_designations_not_altered():
    assert [n for _, n in D.find_designations("03-X-11Б и 03-Х-116")] == ["03-Х-11Б", "03-Х-116"]


def test_text_layer_only_summary_is_draft():
    lines = {1: [tl("60 Ремонт холодильника", 0.27, 0.03, 0.15), tl("D=1000, L=6м", 0.285)]}
    s = extract_summary(lines, D)
    assert s.draft and any("черновик" in i for i in s.issues)
'''

FILES["tests/test_integration_njhj.py"] = r'''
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
'''

FILES["tests/test_excel_exporter.py"] = r'''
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


@pytest.mark.skipif(not DATA.exists(), reason="положите NJHJ.pdf в tests/data")
def test_njhj_text_mode_export_is_draft(tmp_path):
    from app.core.batch import run_batch
    from app.core.settings import load_settings
    s = load_settings(None)
    s["ocr"]["mode"] = "text"
    r = run_batch(DATA, tmp_path / "out", s)
    path, _ = export_batch(r)
    ws = load_workbook(path)[MAIN]
    assert ws.cell(2, 1).value == "110000162125"
    assert ws.cell(2, 3).value == ST_DRAFT
'''

DIRS = ["tests/data", "input", "output"]


def main() -> int:
    existing = [rel for rel in FILES if (ROOT / rel).exists()]
    if existing:
        print("Папка не пустая, ничего не изменено. Уже существуют:")
        for rel in existing:
            print("  -", rel)
        print("Положите create_project.py в НОВУЮ пустую папку и запустите снова.")
        return 1
    problems = []
    for rel, text in FILES.items():
        if rel.endswith(".py"):
            try:
                compile(text, rel, "exec")
            except SyntaxError as exc:
                problems.append(f"{rel}: {exc}")
    if problems:
        print("Ошибка в генераторе (файл скопирован не полностью?). Ничего не создано:")
        for p in problems:
            print("  -", p)
        return 1
    for d in DIRS:
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    for rel, text in FILES.items():
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.lstrip("\n"), encoding="utf-8")
        print("  создан", rel)
    print(f"\nГотово: {len(FILES)} файлов в {ROOT}")
    print("Дальше: положите NJHJ.pdf в tests\\data и установите зависимости (см. инструкцию).")
    return 0


if __name__ == "__main__":
    sys.exit(main())