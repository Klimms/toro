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
    r"(?:[сc]\s?[тtгr]\s?[рp]|страниц[аa])\s*[.,]?\s*(\d{1,2})\s*(?:из|/)\s*(\d{1,2})",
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
