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
