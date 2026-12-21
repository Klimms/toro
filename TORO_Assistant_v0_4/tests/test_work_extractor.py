from app.core.dictionary import load_dictionary
from app.core.models import TextLine
from app.core.work_extractor import extract_summary, parse_params, validate_summary

D = load_dictionary()


def ocr(text, y, x0=0.05, x1=0.30, conf=90.0):
    return TextLine(text, y, y + 0.012, "ocr", conf, x0, x1)


def tl(text, y, x0=0.05, x1=0.30):
    return TextLine(text, y, y + 0.010, "text-layer", None, x0, x1)


def params(text):
    return {(p.kind, p.value, p.unit) for p in parse_params(text)}


def njhj_like(text_layer_pressure="Р=25l40кгс/см2 с", with_title=True, with_head=True):
    p0 = [ocr("Заказ ТОРО № 110000162125", 0.075, 0.05, 0.40),
          ocr("Срок выполнения заказа: с 14.04.2026 по 31.08.2026 Единица оборудования "
              "Холодильник 01-Х-1", 0.285, 0.05, 0.90, 88)]
    if with_title:
        p0 += [ocr("Ремонт 01-Х-1 холодильника с плавающей г", 0.145, 0.10, 0.50),
               ocr("(наименование заказа)", 0.165, 0.22, 0.38, 85)]
    p1 = [ocr("60 Ремонт холодильника", 0.270, 0.03, 0.15),
          ocr("Общий кредитор", 0.270, 0.20, 0.27),
          ocr("D=1000,L=6m,P=25/40xre/cm2 с", 0.288)]
    if with_head:
        p1.append(ocr("плавающей головкой с", 0.303))
    p1 += [ocr("выемкой пучка;", 0.318),
           ocr("Колличество пучков - 1;Колличество трубок в пучке - 597шт.", 0.333),
           ocr("Монтаж, Трубопровод", 0.360, 0.03, 0.15),
           tl(f"D= 1 000,L:6лr,{text_layer_pressure}", 0.290)]
    return {0: p0, 1: p1}


def test_params_from_ocr_line():
    assert params("D=1000,L=6m,P=25/40xre/cm2 с") == {
        ("diameter", "1000", ""), ("length", "6", "м"), ("pressure", "25/40", "")}


def test_params_from_garbled_text_layer():
    found = parse_params("D= 1 000,L:6лr,Р=25l40кгс/см2 с")
    assert {(p.kind, p.value, p.unit) for p in found} == {
        ("diameter", "1000", ""), ("length", "6", "?"), ("pressure", "25/40", "")}
    assert any("разделитель" in p.note for p in found if p.kind == "pressure")


def test_decimal_pressure_kept_as_is():
    assert ("pressure", "28,5/4,0", "") in params("Р=28,5/4,0 кгс")


def test_nominal_pressure_and_du_are_not_parameters():
    assert params("Ду250 Ру63 - 2шт, Ду25 Ру63") == set()


def test_length_followed_by_word_has_no_unit():
    assert ("length", "6000", "") in params("L=6000 с выемкой")


def test_tubes():
    assert ("tubes", "597", "") in params("Колличество трубок в пучке - 597шт.")


def test_summary_njhj_like():
    s = extract_summary(njhj_like(), D)
    assert s.text == "Ремонт 01-Х-1 холодильника с плавающей головкой Ф1000, Р=25/40 кгс, 597тр, L=6000"
    assert s.issues == [], s.issues
    assert not s.draft
    status = {f.kind: f.status for f in s.facts}
    assert status["diameter"] == status["pressure"] == "подтверждено двумя источниками"
    assert status["tubes"] == "один источник"


def test_sources_disagree_on_pressure():
    s = extract_summary(njhj_like("Р=28,5/4,0 кгс/см2 с"), D)
    assert any(i.startswith("Давление") for i in s.issues), s.issues
    assert "28,5" not in s.text


def test_without_title_is_draft():
    s = extract_summary(njhj_like(with_title=False), D)
    assert s.text.startswith("Ремонт 01-Х-1 холодильника")
    assert s.draft and any("наименование заказа" in i for i in s.issues)


def test_truncated_title_not_completed_is_flagged():
    s = extract_summary(njhj_like(with_head=False), D)
    assert any("обрезано" in i for i in s.issues)
    assert "плавающей г," not in s.text


def test_validator_rejects_invented_number():
    issues = validate_summary("Ремонт 01-Х-1 холодильника Р=28,5/4,0 кгс",
                              {"01", "1", "25", "40"}, {"01-Х-1"}, D)
    assert any("28,5" in i for i in issues)


def test_validator_rejects_changed_action():
    hit = D.match_action("Ревизия тр-да №33")
    issues = validate_summary("Ремонт тр-да №33", {"33"}, set(), D, required_action=hit[0])
    assert any("вид работ" in i for i in issues)


def test_validator_rejects_unknown_designation():
    assert validate_summary("Ремонт 03-Х-116", {"03", "116"}, {"03-Х-11Б"}, D)


def test_dictionary_normalization_keeps_meaning():
    assert D.normalize_phrase("Демонтаж и монтаж изоляции 03-Х-11А") == "Демонтаж-монтаж изоляции 03-Х-11А"
    assert D.abbreviate("Ревизия трубопровода №33") == "Ревизия тр-да №33"
    assert D.match_action("Ревизия трубопровода")[0].canonical == "Ревизия"


def test_designations_not_altered():
    assert [n for _, n in D.find_designations("03-X-11Б и 03-Х-116")] == ["03-Х-11Б", "03-Х-116"]


def test_text_layer_only_summary_is_draft():
    lines = {1: [tl("60 Ремонт холодильника", 0.27, 0.03, 0.15), tl("D=1000, L=6м", 0.285)]}
    s = extract_summary(lines, D)
    assert s.draft and any("черновик" in i for i in s.issues)


def test_fix_script_latin_lookalikes_in_title():
    from app.core.work_extractor import fix_script
    text, ch = fix_script("ABP ABT-4 (23.10.2025): Ремонт KЛ ABM-3,3", D.equivalent_letters)
    assert "АВР" in text and "АВТ-4" in text and ch


def test_fix_script_keeps_real_latin_designations():
    from app.core.work_extractor import fix_script
    text, _ = fix_script("Ремонт насоса D=1000 L=6", D.equivalent_letters)
    assert "D=1000" in text and "L=6" in text


def test_fix_script_ignores_mostly_latin_lines():
    from app.core.work_extractor import fix_script
    assert fix_script("ABP KP", D.equivalent_letters) == ("ABP KP", [])
