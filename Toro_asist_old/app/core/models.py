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
