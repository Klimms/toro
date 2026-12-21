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
