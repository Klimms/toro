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
