import pytest

from olx_kaspi_parser.hardware import graphics, laptop_model, processor_year


@pytest.mark.parametrize(
    ("text", "year"),
    [
        ("core i5-8250u", 2018),
        ("i5-1335u", 2023),
        ("i7-1185g7", 2021),
        ("i5-12500h", 2022),
        ("i7 14700kf", 2024),
        ("i5 10 gen", 2020),
        ("core i7 11-го поколения", 2021),
        ("core ultra 7 255h", 2025),
        ("ryzen 5 5600x", 2021),
        ("ryzen 7 pro 7840u", 2023),
        ("12500 рублей", None),
    ],
)
def test_the_year_of_a_processor(text, year):
    assert processor_year(text, None) == year


def test_the_year_of_an_apple_chip():
    assert processor_year("macbook", "m3 pro") == 2023


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("rtx 3060 12gb", "rtx3060"),
        ("rtx4060ti", "rtx4060ti"),
        ("видеокарта 5070", "rtx5070"),
        ("nvidia geforce 1650 ti", "gtx1650ti"),
        ("rx 6900xt", "rx6900"),
        ("geforce mx150", "mx150"),
        ("gtx950m", "gtx950"),
        ("дом 3060", None),
    ],
)
def test_the_name_of_a_graphics_card(text, name):
    found = graphics(text)
    assert (found and found[0]) == name


@pytest.mark.parametrize(
    ("text", "year", "card"),
    [
        ("lenovo legion 5 16irx8", 2023, ""),
        ("legion 5 15imh05h", 2020, ""),
        ("acer nitro an515-55", 2020, ""),
        ("asus tuf fx507zv4", 2022, "rtx4060"),
        ("asus tuf fx506hm", 2021, "rtx3060"),
        ("asus tuf fa507xi", 2023, "rtx4070"),
        ("lenovo thinkpad t480", 2018, ""),
        ("thinkpad t14 gen 2", 2021, ""),
    ],
)
def test_a_laptop_code_tells_the_year_and_the_card(text, year, card):
    model = laptop_model(text)
    assert model and (model.year, model.card) == (year, card)


@pytest.mark.parametrize("text", ["asus tuf gaming", "диван 15 t480", "macbook air 13"])
def test_not_a_laptop_code(text):
    assert laptop_model(text) is None
