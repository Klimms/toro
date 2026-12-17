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
