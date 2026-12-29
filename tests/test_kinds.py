"""What is really for sale. Every advert here is invented."""

import pytest

from olx_kaspi_parser.reading import read
from olx_kaspi_parser.words import words


@pytest.fixture
def kind(make_listing):
    def factory(request: str, title: str, description: str = "") -> object:
        listing = make_listing(title=title, description=description)
        return read(listing, words(request))["kind"].value

    return factory


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("MacBook Air M2", "item"),
        ("MacBook Air M2 + чехол и мышка", "item"),
        ("Ноутбук для учебы MacBook Air", "item"),
        ("Чехол для MacBook Air", "accessory"),
        ("Новый чехол для MacBook Air", "accessory"),
        ("Термостат для macbook", "accessory"),
        ("Матрица на MacBook Air", "part"),
        ("MacBook Air 1:1 копия", "copy"),
        ("Куплю MacBook Air M2", "wanted"),
        ("Срочно выкуп MacBook", "wanted"),
        ("Сдам MacBook в аренду", "rental"),
        ("Ремонт MacBook и iPhone", "service"),
        ("Мастер по MacBook, выезд", "service"),
    ],
)
def test_a_title_tells_what_is_for_sale(kind, title, expected):
    assert kind("macbook air", title) == expected


@pytest.mark.parametrize(
    ("request_", "title", "expected"),
    [
        ("велосипед", "Багажник на велосипед", "accessory"),
        ("велосипед", "Продам детский велосипед", "item"),
        ("велосипед", "Ищете подарок? Продам велосипед", "item"),
        ("кофемашина", "Жернов кофемашины", "accessory"),
        ("кофемашина", "Кофемашины в наличии", "item"),
        ("кофемашина delonghi", "Delonghi жернов кофемашин ECAM", "accessory"),
        ("кофемашина delonghi", "Delonghi кофемашина Magnifica", "item"),
        ("кофемашина delonghi", "Кофе машинка Delonghi", "item"),
        ("dyson v11", "Щётка от Dyson V11", "accessory"),
        ("холодильник", "Полка холодильника", "accessory"),
        ("холодильник", "Продажа холодильников", "item"),
        ("телевизор lg", "Стойка от телевизора LG", "accessory"),
        ("телевизор lg", "Диван, телевизор LG", "item"),
        ("электросамокат", "Руль на электросамокат", "accessory"),
        ("гитара", "Гитара, чехол и тюнер", "item"),
        ("перфоратор makita", "Техника Макита", "item"),
        ("asus tuf", "Вентилятор ноутбука ASUS TUF", "accessory"),
        ("asus tuf", "Продажа ноутбука ASUS TUF", "item"),
        ("чехол iphone 13", "Чехол для iPhone 13", "item"),
        ("айфон 13", "Обмен на айфон, отдам свой 13", "item"),
    ],
)
def test_the_first_noun_is_what_is_for_sale(kind, request_, title, expected):
    assert kind(request_, title) == expected


@pytest.mark.parametrize(
    ("title", "description", "expected"),
    [
        ("AirPods Pro 2", "Качество 1в1, все функции", "copy"),
        ("AirPods Pro 2 люкс", "", "copy"),
        ("AirPods Pro 2", "Топ качество, анимация", "copy"),
        ("AirPods Pro 2", "Оригинал, покупал в магазине", "item"),
        ("AirPods Pro 2", "Продам правый наушник, второй потерял", "part"),
        ("AirPods Pro 2", "Адрес: дом 15, 1/1", "item"),
    ],
)
def test_copies_and_single_earbuds(kind, title, description, expected):
    assert kind("airpods pro", title, description) == expected


@pytest.mark.parametrize(
    ("title", "description", "expected"),
    [
        ("Диван люкс", "Обивка премиум качества", "item"),
        ("Стиральная машина", "Принимаем старые стиральные машины", "wanted"),
        ("Стиральная машина", "Принимаем заказы на доставку", "item"),
        ("Микроволновка", "Для микроволновки поддон, 25 см", "accessory"),
        ("Телевизоры", "50 000 тг, 80 000 тг, 95 000 тг, 120 000 тг и 200 000 тг", "several"),
        ("Самокат", "Цена 50 000 тг, новый стоил 120 000 тг", "item"),
    ],
)
def test_the_text_tells_what_is_for_sale(kind, title, description, expected):
    assert kind(title, title, description) == expected
