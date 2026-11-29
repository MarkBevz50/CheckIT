"""units: an explicit mismatch between the tender unit and the package a store offer is priced for (E1.16)."""

import pytest

from app.services.units import analyze_offer, offer_packs, tender_unit, units_mismatch


@pytest.mark.parametrize(
    "name, expected",
    [
        ("метр квадратний", ("area", 1.0)),
        ("кілограм", ("mass", 1000.0)),
        ("літр", ("volume", 1000.0)),
        ("метр", ("length", 1.0)),
        ("штука", ("piece", 1.0)),
        ("тонна", ("mass", 1_000_000.0)),
        ("рулон", None),
        ("", None),
        (None, None),
    ],
)
def test_tender_units(name, expected):
    assert tender_unit(name) == expected


def test_packs_are_read_from_the_title_in_base_units():
    assert ("area", 20.0) in offer_packs("Пароізоляційна мембрана RoofOK 90г/м2 20 кв.м")
    assert ("mass", 350.0) in offer_packs("Сир кисломолочний Яготинське 5% м/у 350 г")
    assert ("volume", 1500.0) in offer_packs("Вода 1,5 л")
    assert ("length", 50.0) in offer_packs("Сітка 1,5х50 м")
    assert ("piece", 10.0) in offer_packs("Серветки 10 шт")


def test_density_is_not_a_pack():
    # "90г/м2" and "140 г/м2" are grams per square metre, not a 90 g pack
    assert all(kind != "mass" for kind, _ in offer_packs("Мембрана 90г/м2"))
    assert all(kind != "mass" for kind, _ in offer_packs("Склосітка 140 г/м²"))


@pytest.mark.parametrize(
    "unit, title",
    [
        ("метр квадратний", "Пароізоляційна мембрана RoofOK 90г/м2 20 кв.м"),  # a roll of 20 m2
        ("метр квадратний", "Сітка фасадна 1,5х50 м"),  # a length of a roll
        ("кілограм", "Сир кисломолочний Яготинське 5% 350 г"),  # a pack of 350 g
        ("літр", "Вода мінеральна 1,5 л"),
        ("кілограм", "Серветки 10 шт"),
        ("штука", "Набір ручок 12 шт"),
    ],
)
def test_explicit_mismatches(unit, title):
    assert units_mismatch(unit, title)


@pytest.mark.parametrize(
    "unit, title",
    [
        ("кілограм", "Борошно пшеничне 1 кг"),
        ("кілограм", "Борошно пшеничне 1000 г"),  # the same pack
        ("літр", "Олія соняшникова 1 л"),
        ("метр квадратний", "Лінолеум 1 м2"),
        ("штука", "Ручка кулькова синя"),
        ("штука", "Молоко 1 л"),  # a bottle is a piece
        ("кілограм", "Філе курячого охолоджене вагове"),  # nothing recognizable is not a mismatch
        ("рулон", "Плівка 20 м2"),  # a unit that is not a plain measure is not judged
        (None, "Сир 350 г"),
    ],
)
def test_no_explicit_mismatch(unit, title):
    assert units_mismatch(unit, title) is None


# ---- the size in the NAME of a piece item (C07 "Очисник салону Textile Boss 5,3кг") ----------------

@pytest.mark.parametrize(
    "item_name, title",
    [
        ('Очисник салону "Textile Boss" 5,3кг', "Засіб для очищення тканин K2 Tapis Aero 600 мл з щіткою"),  # mass vs volume
        ('Очисник салону "Textile Boss" 5,3кг', "Очисник оббивки 1 кг"),  # another size of the same dimension
        ('Холодний віск "Cherry wax" 4,8 кг', "Віск холодний NOWAX 5L"),  # kg against litres: different dimensions
    ],
)
def test_a_piece_with_a_size_in_its_name_is_not_comparable_with_another_size_or_dimension(item_name, title):
    assert units_mismatch("штука", title, item_name)


@pytest.mark.parametrize(
    "item_name, title",
    [
        ('Автошампунь "X Foam" 20кг', "Автошампунь X Foam 20 кг каністра"),
        ('Активна піна "Turbo X10" 10,5 кг', "Активна піна 10 кг"),  # within 10 %
        ('Очисник салону "Textile Boss" 5,3кг', "Засіб для чистки тканин Dr.Marcus"),  # the offer declares nothing
        ("Кетчуп", "Кетчуп 450 г"),  # no size in the tender name
    ],
)
def test_a_piece_with_a_size_in_its_name_is_compared_when_the_pack_matches_or_is_not_declared(item_name, title):
    assert units_mismatch("штука", title, item_name) is None


def test_the_name_size_does_not_apply_when_the_tender_unit_is_a_measure():
    # a price per kilogram: a "4,8 кг" in the name does not matter, the unit decides
    assert units_mismatch("кілограм", "Віск 1 кг", 'Віск "Cherry wax" 4,8 кг') is None


# ---- E1.17: the Prozorro unit code ---------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "code, expected",
    [("KGM", ("mass", 1000.0)), ("GRM", ("mass", 1.0)), ("LTR", ("volume", 1000.0)), ("MLT", ("volume", 1.0)),
     ("MTK", ("area", 1.0)), ("MTR", ("length", 1.0)), ("PCE", ("piece", 1.0)), ("H87", ("piece", 1.0)), ("kgm", ("mass", 1000.0))],
)
def test_the_unit_code_decides_before_the_name(code, expected):
    assert tender_unit("щось незрозуміле", code) == expected


def test_a_code_outside_the_table_falls_back_to_the_name_and_is_logged_once(monkeypatch):
    from app.services import units

    units._unknown_codes_logged.discard("RO")
    messages = []
    monkeypatch.setattr(units.logger, "warning", messages.append)
    assert tender_unit("кілограм", "RO") == ("mass", 1000.0)
    assert tender_unit("кілограм", "RO") == ("mass", 1000.0)
    assert len(messages) == 1 and "RO" in messages[0]


# ---- E2.5: the price of an offer per unit of the tender ------------------------------------------------------------

def offer(title, **extra):
    return {"title": title, **extra}


def analyze(unit, title, price, item_name="Товар", unit_code=None, **extra):
    return analyze_offer(unit, item_name, offer(title, **extra), price, unit_code)


@pytest.mark.parametrize(
    "unit, title, price, pack, unit_price",
    [
        ("кілограм", "Сир кисломолочний 350 г", 78.4, "350 г", 224.0),
        ("кілограм", "Борошно пшеничне 1 кг", 40.0, "1 кг", 40.0),
        ("кілограм", "Борошно 1000 г", 40.0, "1 кг", 40.0),
        ("літр", "Вода мінеральна 1,5 л", 30.0, "1,5 л", 20.0),
        ("літр", "Сік 200 мл", 10.0, "200 мл", 50.0),
        ("метр квадратний", "Мембрана 20 кв.м", 428.0, "20 м²", 21.4),
        ("метр", "Сітка 1,5х50 м", 1350.0, "50 м", 27.0),
        ("грам", "Перець чорний мелений 20 г", 20.99, "20 г", 1.0495),
        ("кілограм", "Крупа гречана 0,9 кг", 45.0, "900 г", 50.0),
    ],
)
def test_the_price_is_converted_to_the_tender_unit_from_the_title(unit, title, price, pack, unit_price):
    result = analyze(unit, title, price)
    assert result["status"] == "ok" and result["pack_source"] == "title"
    assert result["pack"] == pack
    assert result["unit_price"] == pytest.approx(unit_price, rel=1e-3)
    assert result["factor"] == pytest.approx(unit_price / price, rel=1e-3)


def test_a_multipack_is_the_size_times_the_count():
    result = analyze("кілограм", "Пластівці вівсяні 900 г х 10 шт", 450.0)
    assert result["status"] == "ok" and result["pack"] == "9 кг"
    assert result["unit_price"] == pytest.approx(50.0)
    assert analyze("кілограм", "Пластівці вівсяні 10 x 900 г", 450.0)["pack"] == "9 кг"


def test_a_set_of_pieces_gives_the_price_per_piece_for_a_piece_tender():
    result = analyze("штука", "Набір ручок 12 шт", 120.0)
    assert result["status"] == "ok" and result["unit_price"] == pytest.approx(10.0)


def test_a_piece_tender_without_a_set_is_compared_as_it_is():
    result = analyze("штука", "Ручка кулькова синя", 10.0)
    assert result["status"] == "ok" and result["unit_price"] == 10.0 and result["factor"] == 1.0


def test_the_structured_size_of_the_store_comes_before_the_title():
    # Silpo gives the displayed size: the title may say nothing
    result = analyze("літр", "Сік яблучний", 49.0, size_text="0,95л", ratio="шт", sold_by_weight=False)
    assert result["status"] == "ok" and result["pack_source"] == "field"
    assert result["unit_price"] == pytest.approx(49.0 / 0.95)


def test_a_structured_sold_by_weight_flag_means_the_price_is_per_kilogram():
    result = analyze("кілограм", "Філе курячого", 189.0, sold_by_weight=True)
    assert result["status"] == "ok" and result["pack_source"] == "field" and result["unit_price"] == 189.0
    assert analyze("грам", "Філе курячого", 189.0, sold_by_weight=True)["unit_price"] == pytest.approx(0.189)


def test_the_words_sold_by_weight_confirm_a_price_per_kilogram():
    result = analyze("кілограм", "Філе куряче охолоджене вагове", 189.0)
    assert result["status"] == "ok" and result["pack_source"] == "title_word" and result["unit_price"] == 189.0
    assert analyze("кілограм", "Мясо на вагу", 200.0)["pack_source"] == "title_word"


@pytest.mark.parametrize(
    "unit, title, why",
    [
        ("кілограм", "Тушка курки 0,7-1,5 кг", "діапазон"),  # only a range: not confirmed
        ("кілограм", "Філе куряче охолоджене", "не вказано"),  # nothing declared
        ("кілограм", "Набір 350 г і 700 г", "кілька"),  # several sizes
        ("метр квадратний", "Лінолеум", "не вказано"),
    ],
)
def test_an_offer_without_a_confirmed_package_is_pack_unknown(unit, title, why):
    result = analyze(unit, title, 100.0)
    assert result["status"] == "pack_unknown" and why in result["reason"]
    assert result["unit_price"] is None


def test_a_range_is_accepted_when_a_field_or_a_word_confirms_the_price_per_kilogram():
    assert analyze("кілограм", "Тушка курки 0,7-1,5 кг", 100.0, sold_by_weight=True)["status"] == "ok"
    assert analyze("кілограм", "Тушка курки 0,7-1,5 кг вагова", 100.0)["pack_source"] == "title_word"


@pytest.mark.parametrize(
    "unit, title",
    [("кілограм", "Вода 1,5 л"), ("літр", "Борошно 1 кг"), ("метр квадратний", "Сітка 50 м"), ("кілограм", "Серветки 10 шт")],
)
def test_another_dimension_or_a_set_of_pieces_cannot_be_converted(unit, title):
    assert analyze(unit, title, 100.0)["status"] == "mismatch"


def test_the_unit_code_is_used_by_the_analysis():
    assert analyze("щось", "Борошно 500 г", 20.0, unit_code="KGM")["unit_price"] == pytest.approx(40.0)


def test_a_unit_that_is_not_a_measure_compares_only_the_size_in_the_item_name():
    assert analyze("рулон", "Плівка 20 м2", 100.0, item_name="Плівка 20 м2")["status"] == "ok"
    assert analyze("рулон", "Плівка 50 м2", 100.0, item_name="Плівка 20 м2")["status"] == "mismatch"
