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


def fix_script(text: str, equivalent: dict[str, str]) -> tuple[str, list[str]]:
    """Латинские буквы, неотличимые от кириллических (ABP, TOPO), → кириллица.
    Только внутри слов, где все буквы заменяемы, либо где уже есть кириллица,
    и только в строке, где кириллицы больше половины букв. Слова с D, L, F и т.п. не трогаются."""
    letters = [ch for ch in text if ch.isalpha()]
    cyr = sum("А" <= ch <= "я" or ch in "Ёё" for ch in letters)
    foreign = sum("A" <= ch <= "z" and ch not in equivalent for ch in letters)
    if cyr == 0 or cyr < foreign:          # нет кириллицы или строка в основном по-латински
        return text, []
    changed, out = [], []
    for tok in text.split(" "):
        tl = [ch for ch in tok if ch.isalpha()]
        latin = [ch for ch in tl if "A" <= ch <= "z"]
        if latin and all(ch in equivalent for ch in latin):
            new = "".join(equivalent.get(ch, ch) for ch in tok)
            if new != tok:
                changed.append(f"{tok}→{new}")
            tok = new
        out.append(tok)
    return " ".join(out), changed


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
        msg = "не найдено обозначение оборудования (ни в наименовании, ни в шапке)"
        if s.title:
            s.notes.append(msg)
        else:
            s.issues.append(msg)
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
    # Параметры, которые основное распознавание не смогло прочитать (D→«2», L→«Г» и т.п.),
    # но которые нашлись при повторном чтении строки. Берём только такие, и всегда с пометкой.
    reread = [l for l in others if l.source == "ocr-line"]
    rescued: dict[str, tuple[Param, TextLine]] = {}
    for line in sorted(reread, key=lambda l: (l.y0, l.x0)):
        for prm in parse_params(line.text):
            if prm.kind not in by_kind and prm.kind not in rescued:
                rescued[prm.kind] = (prm, line)
    facts: dict[str, Fact] = {}
    for kind, (prm, line) in rescued.items():
        f = Fact(kind, prm.value, main.page, "ocr-line", prm.raw, line.conf, prm.unit,
                 status="один источник (повторное чтение строки)")
        f.note = prm.note
        s.issues.append(f"{KIND_RU[kind]} «{prm.value}» найден только при повторном чтении строки "
                        f"(основное распознавание его не прочитало) — сверьте со сканом "
                        f"стр. {main.page + 1}")
        facts[kind] = f
        s.facts.append(f)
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
        s.title, changed = fix_script(s.title, d.equivalent_letters)
        if changed:
            s.notes.append("латинские буквы в наименовании заменены на кириллицу: " + ", ".join(changed))
        s.title_truncated = len(" ".join(s.title.split())) >= int(d.title.get("max_printed_length", 40))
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
        msg = "не найдена строка основной работы в таблице операций"
        if s.title and not s.title_truncated:
            s.notes.append(msg + "; содержание взято из наименования заказа без параметров")
        else:
            s.issues.append(msg)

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
