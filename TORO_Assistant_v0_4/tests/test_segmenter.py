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
