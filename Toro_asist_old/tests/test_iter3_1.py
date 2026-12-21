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
