"""units: an explicit mismatch between the tender unit and the package a store offer is priced for (E1.16)."""

import pytest

from app.services.units import offer_packs, tender_unit, units_mismatch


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
