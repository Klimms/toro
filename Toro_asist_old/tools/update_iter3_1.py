"""Обновление TORO Assistant до 0.3.1: ориентация страниц, проверка текстового слоя,
вид работ в любом месте наименования, обозначения вида К-7.

Запуск из папки проекта:  python tools\\update_iter3_1.py
Файлы заменяются ЦЕЛИКОМ; прежние версии копируются в backup\\iter3_1_<дата>.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES: dict[str, str] = {}

FILES["app/core/text_source.py"] = r'''
"""Строки текста страницы: текстовый слой PDF и локальный Tesseract OCR.

Ориентация скана определяется для каждой страницы: изображение распознаётся
под разными углами, выбирается вариант с наибольшим числом осмысленных
русских слов (уверенность OCR для этого не годится: мусор бывает «уверенным»).
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import pymupdf as fitz

from .models import TextLine

WINDOWS_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
GEOMETRY_TOLERANCE = 0.02
SEPARATOR_TOKENS = {"|", "||", "[", "]", "{", "}"}

CYR_WORD = re.compile(r"[А-Яа-яЁё]+")
CYR_VOWELS = set("аеёиоуыэюя")
WORD_STRIP = ".,:;()[]{}«»\"'!?-–—/\\№"
GOOD_SCORE = 250.0        # распознано хорошо — другие углы не пробуем
LOW_SCORE = 60.0          # ниже — страница почти не читается
TEXT_LAYER_MIN_WORDS = 8
TEXT_LAYER_MIN_RATIO = 0.05


def good_words(text: str) -> list[str]:
    """Слова, похожие на настоящие русские: только кириллица, от 4 букв,
    есть и гласные, и согласные, не меньше 3 разных букв."""
    out = []
    for token in text.split():
        word = token.strip(WORD_STRIP)
        if len(word) < 4 or not CYR_WORD.fullmatch(word):
            continue
        lw = word.lower()
        vowels = sum(ch in CYR_VOWELS for ch in lw)
        if 0 < vowels < len(lw) and len(set(lw)) >= 3:
            out.append(word)
    return out


def text_quality(lines: list[TextLine]) -> tuple[int, float]:
    """(число осмысленных слов, их доля среди всех слов)."""
    tokens = sum(len(l.text.split()) for l in lines)
    good = sum(len(good_words(l.text)) for l in lines)
    return good, (good / tokens if tokens else 0.0)


def text_layer_usable(lines: list[TextLine]) -> bool:
    good, ratio = text_quality(lines)
    return good >= TEXT_LAYER_MIN_WORDS and ratio >= TEXT_LAYER_MIN_RATIO


def ocr_score(lines: list[TextLine]) -> float:
    total = 0.0
    for l in lines:
        conf = l.conf if l.conf is not None else 50.0
        total += len("".join(good_words(l.text))) * conf / 100
    return total


def rotated(img, angle: int):
    """Поворот изображения против часовой стрелки на angle градусов."""
    return img if angle % 360 == 0 else img.rotate(angle, expand=True)


def text_layer_lines(page: "fitz.Page") -> list[TextLine]:
    """Строки текстового слоя в координатах страницы, как она видна на экране."""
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
        os.environ.setdefault("OMP_THREAD_LIMIT", "1")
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
        """Изображение страницы, как она видна на экране (вызывать в основном потоке)."""
        from PIL import Image, ImageOps
        pix = page.get_pixmap(dpi=self.dpi, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)

    def recognize(self, img) -> tuple[list[TextLine], int, str]:
        """Распознавание с подбором ориентации (можно вызывать из рабочих потоков).
        Возвращает строки, угол поворота изображения и примечание."""
        # Формы ТОРО альбомные: книжное изображение почти наверняка лежит боком.
        order = [90, 270, 0, 180] if img.height > img.width else [0, 180, 90, 270]
        tried: dict[int, tuple[float, list[TextLine]]] = {}
        osd_asked = False
        while order:
            angle = order.pop(0)
            lines = self._lines(rotated(img, angle))
            score = ocr_score(lines)
            tried[angle] = (score, lines)
            if score >= GOOD_SCORE:
                break
            if self.osd and not osd_asked:
                osd_asked = True
                hint = self._osd_angle(img)
                if hint is not None and hint in order:
                    order.remove(hint)
                    order.insert(0, hint)
        best = max(tried, key=lambda a: tried[a][0])
        score, lines = tried[best]
        notes = []
        if best:
            notes.append(f"изображение повёрнуто на {best}° для распознавания")
        if len(tried) > 1:
            notes.append("ориентация подобрана перебором ("
                         + ", ".join(f"{a}°: {tried[a][0]:.0f}" for a in tried) + ")")
        if score < LOW_SCORE:
            notes.append(f"низкое качество распознавания (оценка {score:.0f})")
        return lines, best, "; ".join(notes)

    def _lines(self, img) -> list[TextLine]:
        data = self._pt.image_to_data(img, lang=self.lang, config=f"--psm {self.psm}",
                                      output_type=self._pt.Output.DICT)
        return group_words(data, img.width, img.height, self.column_gap)

    def _osd_angle(self, img) -> int | None:
        """Подсказка Tesseract OSD в виде угла для rotated(); None — подсказки нет."""
        try:
            osd = self._pt.image_to_osd(img, output_type=self._pt.Output.DICT)
            if float(osd.get("orientation_conf", 0)) < 1.5:
                return None
            return (-int(osd.get("rotate", 0))) % 360
        except Exception:
            return None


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

FILES["app/core/dictionary.py"] = r'''
"""Словарь типовых работ: данные в config/work_dictionary.json, логика здесь."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = ROOT / "config" / "work_dictionary.json"
DEFAULT_HEADER_PATTERNS = [r"(?<![\w-])[А-ЯЁA-Z]{1,3}-\d{1,4}[А-ЯЁA-Z]?(?![\w-])"]
LATIN_LOOK = {"A": "А", "B": "В", "C": "С", "E": "Е", "H": "Н", "K": "К", "M": "М",
              "O": "О", "P": "Р", "T": "Т", "X": "Х"}
LATIN_WORD = re.compile(r"(?<![A-Za-zА-Яа-яЁё0-9])[ABCEHKMOPTX]{2,}(?![A-Za-zА-Яа-яЁё0-9])")
HAS_CYR = re.compile(r"[А-Яа-яЁё]")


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
    header_patterns: list[re.Pattern]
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

    def find_action(self, text: str) -> tuple[Action, int, int] | None:
        """Первый вид работ в любом месте текста: (действие, начало, длина).
        Учитываются только целые слова: «ремонта» не считается «Ремонтом»."""
        for pos, ch in enumerate(text):
            if not ch.isalpha():
                continue
            if pos and text[pos - 1].isalnum():
                continue
            hit = self.match_action(text[pos:])
            if hit:
                return hit[0], pos, hit[1]
        return None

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

    def fix_latin(self, text: str) -> tuple[str, list[str]]:
        """Слова только из латинских двойников (ABP) → кириллица (АВР).
        Слова с цифрами (PM05) и смешанные не трогаются."""
        if not HAS_CYR.search(text):
            return text, []
        changed: list[str] = []

        def rep(m):
            new = "".join(LATIN_LOOK[c] for c in m.group(0))
            changed.append(f"{m.group(0)}→{new}")
            return new
        return LATIN_WORD.sub(rep, text), changed

    def _norm(self, raw: str) -> str:
        return "".join(self.equivalent_letters.get(ch, ch) for ch in raw).upper()

    def find_designations(self, text: str) -> list[tuple[str, str]]:
        """(как в тексте, нормализованное) по строгим шаблонам (вида 01-Х-1).
        Меняются только одинаковые по виду латинские/кириллические буквы."""
        out = []
        for pat in self.equipment_patterns:
            for m in pat.finditer(text):
                out.append((m.group(0), self._norm(m.group(0))))
        return out

    def find_header_designations(self, text: str) -> list[str]:
        """Обозначения в шапке: строгие шаблоны + короткие вида К-7, Е-101А."""
        out = [n for _, n in self.find_designations(text)]
        for pat in self.header_patterns:
            for m in pat.finditer(text):
                norm = self._norm(m.group(0))
                if norm not in out and not any(norm in o for o in out):
                    out.append(norm)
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
        header_patterns=[re.compile(x) for x in
                         raw.get("header_equipment_patterns", DEFAULT_HEADER_PATTERNS)],
        equivalent_letters=dict(raw.get("equivalent_letters", {})),
        params=dict(raw.get("parameters", {})),
        title=dict(raw.get("title", {})),
    )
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
  "header_equipment_patterns": [
    "(?<![\\w-])[А-ЯЁA-Z]{1,3}-\\d{1,4}[А-ЯЁA-Z]?(?![\\w-])"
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

FILES["app/core/work_extractor.py"] = r'''
"""Краткое содержание работ ПРАВИЛАМИ, с доказательствами (без нейросети).

Каждое значение итоговой строки имеет источник: страницу, вид текста
(OCR / текстовый слой) и исходный фрагмент. Итог проверяется validate_summary().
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
HEADER_LABELS = ("единица оборуд", "техническое место")
TRAIL = " .,;:-–—"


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
    rest = title[hit[1] + hit[2]:] if hit else title
    for raw, _ in d.find_designations(rest):
        rest = rest.replace(raw, " ")
    words = re.findall(r"[А-Яа-яЁё]{4,}", rest)
    if not words:
        return ""
    w = low(words[0])
    return w[:max(4, len(w) - 3)]


def choose_main(ops: list[Operation], title: str,
                d: WorkDictionary) -> tuple[Operation | None, bool]:
    """(операция, сопоставлена ли с наименованием)."""
    if not ops:
        return None, False
    if not title:
        with_params = [o for o in ops if parse_params(o.text)]
        return (with_params or ops)[0], True
    hit = d.find_action(title)
    stem = _object_stem(title, hit, d)
    cands = [o for o in ops if stem and stem in low(o.text)]
    same = [o for o in cands if hit and o.action is hit[0]]
    cands = same or cands
    if not cands:
        return ([o for o in ops if parse_params(o.text)] or ops)[0], False
    with_params = [o for o in cands if parse_params(o.text)]
    return (with_params or cands)[0], True


def _designation(s: WorkSummary, page_lines, d: WorkDictionary, main: Operation | None):
    title_des = [n for _, n in d.find_designations(s.title)] if s.title else []
    header: list[str] = []
    for p in sorted(page_lines):
        for l in page_lines[p]:
            t = low(l.text)
            pos = [t.find(x) for x in HEADER_LABELS if x in t]
            if not pos:
                continue
            for n in d.find_header_designations(l.text[min(pos):]):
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
        base = " ".join(words).rstrip(TRAIL)
        allowed |= _nums(s.title)
    elif main:
        base = re.split(r"[,;]|\s(?=[DДФРPL]\s*[=:])", main.first)[0].strip()
    if not base:
        return "", allowed
    if main:
        allowed |= _nums(main.text)
    in_base = {n for _, n in d.find_designations(base)} | set(d.find_header_designations(base))
    if designation and designation not in in_base:
        hit = d.find_action(base)
        if hit:
            n = hit[1] + hit[2]
            base = f"{base[:n]} {designation}{base[n:]}"
            s.notes.append(f"в формулировку добавлено обозначение {designation} из шапки заказа")
        else:
            s.notes.append(f"обозначение {designation} из шапки не добавлено в формулировку: "
                           "в наименовании не найден вид работ")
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
            continue
        parts.append(fmt.get(f"{kind}_format", "{value}").format(value=value))
    text = base
    if parts:
        text += fmt.get("first_separator", " ") + fmt.get("separator", ", ").join(parts)
    text = d.abbreviate(d.normalize_phrase(text))
    text, fixed = d.fix_latin(text)
    if fixed:
        s.notes.append("латинские буквы заменены на русские: " + ", ".join(fixed))
    return text, allowed


def validate_summary(text: str, allowed_numbers: set[str], known_designations: set[str],
                     d: WorkDictionary, required_action: Action | None = None) -> list[str]:
    """Проверка итоговой строки по исходным данным (для правил и для нейросети)."""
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
        hit = d.find_action(text)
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
    main, matched = choose_main(ops, s.title, d)
    if main is None:
        s.issues.append("не найдена строка основной работы в таблице операций")
    else:
        s.main_operation = f"стр. {main.page + 1} [{main.source}]: {main.text}"
        if not matched:
            s.issues.append("основная работа не сопоставлена с наименованием; параметры из "
                            f"таблицы не добавлены. Первая операция: стр. {main.page + 1}: "
                            f"{main.text[:120]}")
            main = None

    designation, known = _designation(s, page_lines, d, main)
    facts = _param_facts(s, main, page_lines, min_conf) if main else {}
    text, allowed = compose(s, main, designation, facts, d)
    s.text = text
    allowed |= _nums(designation)
    title_hit = d.find_action(s.title) if s.title else None
    s.issues.extend(validate_summary(text, allowed, known, d, title_hit[0] if title_hit else None))
    ocr_used = any(f.source == "ocr" for f in s.facts) or (main is not None and main.source == "ocr")
    if not s.title or not ocr_used:
        s.draft = True
        why = "без наименования заказа" if not s.title else "только по текстовому слою PDF"
        s.issues.append(f"черновик: содержание собрано {why} — сверьте со сканом")
    return s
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
'''

FILES["tools/diagnose_pdf.py"] = r'''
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
'''

FILES["tools/check_project.py"] = r'''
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
'''

FILES["tests/test_iter3_1.py"] = r'''
from PIL import Image

from app.core.dictionary import load_dictionary
from app.core.models import TextLine
from app.core.text_source import TesseractOCR, text_layer_usable
from app.core.work_extractor import extract_summary

D = load_dictionary()

GARBAGE = ["тшuoD_\\Фх(r.Фý", "ъФEJsc;Хт", "йоPzЁ,оФdzo1оом9оlчц)ч", "ФФФJiэrз Еl",
           ".ооо .ооФ .оФ _ооо", "lоэl9оьоNФроigою"]
READABLE = ["Срок выполнения заказа: с 01.01.2026 по 31.12.2026 Категория ремонта",
            "Производство работ осуществляется на территории действующего предприятия",
            "Демонтаж/монтаж после ремонта аппарата, изоляции из матов минеральных",
            "Заказ сдал Заказ принял Распечатал Стр. 1 из 1"]


def tl(text, y=0.5):
    return TextLine(text, y, y + 0.01, "text-layer")


def ocr(text, y, x0=0.05, x1=0.30, conf=90.0):
    return TextLine(text, y, y + 0.012, "ocr", conf, x0, x1)


def test_garbage_text_layer_rejected():
    assert not text_layer_usable([tl(t) for t in GARBAGE * 5])


def test_readable_text_layer_accepted():
    assert text_layer_usable([tl(t) for t in READABLE])


class FakeOCR(TesseractOCR):
    """Имитация Tesseract: читает текст, только если изображение альбомное."""
    def __init__(self):
        self.osd = False
        self.calls = []

    def _lines(self, img):
        self.calls.append(img.size)
        if img.width > img.height:
            return [ocr(t, 0.1 + 0.05 * k) for k, t in enumerate(READABLE * 4)]
        return [ocr("lоэl9оьо ФФФ", 0.5, conf=30.0)]


def test_portrait_scan_of_landscape_form_rotated_first_try():
    o = FakeOCR()
    lines, angle, note = o.recognize(Image.new("L", (100, 160), 255))
    assert angle == 90 and len(o.calls) == 1 and lines
    assert "повёрнуто" in note


def test_landscape_page_not_rotated():
    o = FakeOCR()
    _, angle, note = o.recognize(Image.new("L", (160, 100), 255))
    assert angle == 0 and len(o.calls) == 1 and note == ""


def test_unreadable_page_tries_all_angles_and_flags():
    class Blank(FakeOCR):
        def _lines(self, img):
            self.calls.append(img.size)
            return []
    o = Blank()
    _, _, note = o.recognize(Image.new("L", (100, 160), 255))
    assert len(o.calls) == 4 and "низкое качество" in note


def test_find_action_after_prefix():
    a, pos, _ = D.find_action("АВР Монтаж защиты резервуара 630 ИТЗ")
    assert a.canonical == "Монтаж" and pos == 4
    assert D.find_action("ABP. 23.10.2025 АВТ-4 Ремонт КЛ")[0].canonical == "Ремонт"
    assert D.find_action("после ремонта аппарата") is None


def test_fix_latin():
    assert D.fix_latin("ABP. 23.10.2025 АВТ-4 Ремонт КЛ")[0] == "АВР. 23.10.2025 АВТ-4 Ремонт КЛ"
    assert D.fix_latin("Ремонт L=6000, PM05")[0] == "Ремонт L=6000, PM05"


def test_header_designations():
    assert D.find_header_designations("Колонна К-7") == ["К-7"]
    assert D.find_header_designations("Холодильник 01-Х-1") == ["01-Х-1"]
    assert D.find_header_designations("Установка ЭЛОУ-АВТ-4") == []


def test_title_without_action_takes_no_foreign_params():
    p = {9: [ocr("Заказ ТОРО № 140000002490", 0.05, 0.05, 0.40),
             ocr("Доп к ТОРО 130000002208 АВР 23.10.25. Ре", 0.145, 0.10, 0.50),
             ocr("(наименование заказа)", 0.165, 0.22, 0.38),
             ocr("Единица оборудования К-7 Колонна К-7", 0.20, 0.50, 0.90),
             ocr("70 Производство работ", 0.30, 0.03, 0.15),
             ocr("осуществляется на территории", 0.315),
             ocr("130 Демонтаж/монтаж после", 0.40, 0.03, 0.15),
             ocr("ремонта аппарата, изоляции D=1000", 0.415)]}
    s = extract_summary(p, D)
    assert s.text == "Доп к ТОРО 130000002208 АВР 23.10.25"
    assert "1000" not in s.text
    assert any("обрезано" in i for i in s.issues)
    assert any("не сопоставлена" in i for i in s.issues)
    assert any(f.kind == "equipment" and f.value == "К-7" for f in s.facts)


def test_title_with_prefix_finds_action():
    p = {0: [ocr("АВР Монтаж защиты резервуара 630", 0.145, 0.10, 0.50),
             ocr("(наименование заказа)", 0.165, 0.22, 0.38),
             ocr("Единица оборудования Резервуар Р-630", 0.20, 0.50, 0.90)],
         1: [ocr("10 Монтаж защиты резервуара", 0.30, 0.03, 0.15)]}
    s = extract_summary(p, D)
    assert s.text == "АВР Монтаж Р-630 защиты резервуара 630", s.text
    assert s.issues == [], s.issues
'''


def main() -> int:
    if not (ROOT / "app" / "core" / "batch.py").exists():
        print("Запустите из папки проекта: python tools\\update_iter3_1.py")
        return 1
    problems = []
    for rel, text in FILES.items():
        body = text.lstrip("\n")
        if rel.endswith(".py"):
            try:
                compile(body, rel, "exec")
            except SyntaxError as exc:
                problems.append(f"{rel}: {exc}")
        elif rel.endswith(".json"):
            try:
                json.loads(body)
            except ValueError as exc:
                problems.append(f"{rel}: {exc}")
    if problems:
        print("ОБНОВЛЕНИЕ НЕ ПРИМЕНЕНО (файл обновления скопирован не полностью?):")
        for p in problems:
            print("  -", p)
        return 1
    backup = ROOT / "backup" / f"iter3_1_{datetime.now():%Y%m%d_%H%M%S}"
    for rel in FILES:
        src = ROOT / rel
        if src.exists():
            dst = backup / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    for rel, text in FILES.items():
        dst = ROOT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text.lstrip("\n"), encoding="utf-8")
        print("  записан", rel)
    print(f"Копии прежних файлов: {backup}\n\nПроверка проекта:")
    return subprocess.call([sys.executable, str(ROOT / "tools" / "check_project.py")],
                           cwd=str(ROOT))


if __name__ == "__main__":
    sys.exit(main())