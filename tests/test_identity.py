import pytest

from olx_kaspi_parser.identity import advert_keys, item, same_item


@pytest.mark.parametrize(
    ("wanted", "title", "same"),
    [
        ("iphone 13", "Айфон 13 128", True),
        ("iphone 13", "iPhone 13 Pro", False),
        ("iphone 13", "iPhone 12", False),
        ("iphone 13", "iPhone", None),
        ("iphone 13 pro", "iPhone 13 Pro Max", False),
        ("macbook air m2", "MacBook Air M2 2022", True),
        ("macbook air m2", "MacBook Air M1", False),
        ("macbook air m2", "MacBook Air", None),
        ("macbook air m2", "MacBook Pro M2", False),
        ("macbook m2", "MacBook Pro M2", True),
        ("samsung s23", "Samsung S23 Ultra", False),
        ("ps5", "PlayStation 5 Slim", True),
        ("ps5", "PlayStation 5 Pro", False),
        ("ps5", "PlayStation 4", False),
        ("ps5 slim", "PlayStation 5", None),
        ("rtx 3060", "Palit RTX 3060", True),
        ("rtx 3060", "RTX 3060 Ti", False),
        ("rtx 3060", "Игровой компьютер RTX 3060", False),
        ("видеокарта rtx 3060", "AsRock B660M DDR5 Материнская плата", False),
        ("детская кроватка", "Кровать детская", True),
        ("самокат xiaomi", "Электросамокат Xiaomi", True),
        ("пылесос dyson", "Пылесос Samsung", None),
        ("скрипка", "Гитара", False),
        ("скрипка 4/4", "Скрипка 4/4 Yamaha", True),
        ("скрипка 4/4", "Скрипка 1/4 для ребенка", False),
        ("скрипка 4/4", "Скрипка с футляром", None),
        ("шины 205/55 r16", "Шины 205-55-16 зимние", True),
        ("шины 205/55 r16", "Шины 205/60 R16", False),
        ("шины 205/55 r16", "Зимняя велопокрышка, шина 26x4.0", False),
        ("кроссовки 42 размер", "Кроссовки р. 42", True),
        ("кроссовки 42 размер", "Кроссовки 41-43", True),
        ("кроссовки 42 размер", "Кроссовки 38 размер", False),
        ("куртка xl", "Куртка размер M", False),
        ("телевизор 55 дюймов", "Телевизор Samsung 139 см", True),
        ("телевизор 55", "Телевизор LG 43LM5772", False),
        ("стиральная машина 7 кг", "Стиральная машина LG на 6 кг", False),
        ("монитор 144 гц", "Монитор 165 Гц", True),
        ("apple watch 8 45мм", "Apple Watch 8 41mm", False),
        ("коляска 3 в 1", "Коляска 2 в 1", False),
        ("кровать 160x200", "Кровать 200*160", True),
        ("велосипед 26", "Велосипед 24 колеса", False),
        ("видеокарта rtx 3060 12 гигов", "Видеокарта RTX 3060 12GB", True),
        ("шкаф-купе 2 метра", "Шкаф-купе 2 м", True),
        ("аккумулятор 60 ач", "Аккумулятор 60Ah", True),
        ("ps5 с дисководом и двумя геймпадами", "PS5 Slim", None),
        ("ps5 с дисководом", "PS5 с дисководом", True),
        ("ноутбук с rtx 4070", "Ноутбук Lenovo RTX 4060", False),
        ("фотоаппарат sony a6400", "Sony a6400 kit 16-50mm", True),
        ("фотоаппарат sony a6400", "Продам Sony A6400", True),
        ("фотоаппарат sony a6400", "Объектив для Sony a6400", False),
        ("фотоаппарат sony a6400", "Sony ZV-E10", False),
        ("canon r50", "Фотоаппарат Canon EOS R50 плюс объектив Kit 18-45mm", True),
        ("iphone 8", "Айфон 8 плюс 64 гб", False),
        ("пылесос dyson v11", "Dyson V11 Absolute", True),
        ("робот пылесос xiaomi s10", "Samsung Galaxy S10", False),
        ("чехол samsung s23", "Samsung S23", False),
    ],
)
def test_same_item(make_listing, wanted, title, same):
    assert same_item(item(wanted), make_listing(title=title)) is same


def test_the_description_names_what_the_title_leaves_out(make_listing):
    listing = make_listing(title="MacBook Air", description="Чип M2, 2022 год")
    assert same_item(item("macbook air m2"), listing) is True


def test_the_description_does_not_name_a_brand_for_a_title_with_its_own(make_listing):
    text = "Продаю, потому что взяли дайсон"
    other = make_listing(title="Робот-пылесос Roborock S7", description=text)
    plain = make_listing(title="Пылесос беспроводной", description="Dyson V11, все насадки")
    assert same_item(item("пылесос dyson"), other) is None
    assert same_item(item("пылесос dyson"), plain) is True


def test_one_advert_posted_twice_shares_a_key(make_listing):
    text = "Продаю свой ноутбук, пользовался аккуратно, всегда лежал дома в чехле"
    first = make_listing(title="MacBook", description=text)
    second = make_listing(title="Макбук срочно", description=text, price=290_000, source="kaspi")
    other = make_listing(title="MacBook Air 13", description="Другое объявление")
    assert set(advert_keys(first)) & set(advert_keys(second))
    assert not set(advert_keys(first)) & set(advert_keys(other))


def test_different_people_may_write_the_same_short_title(make_listing):
    first, second = (make_listing(title="iPhone 13", price=200_000) for _ in range(2))
    assert not set(advert_keys(first)) & set(advert_keys(second))


def test_the_same_short_advert_on_both_sites(make_listing):
    fields = {"title": "iPhone 13", "price": 200_000, "description": "Продам свой, торг"}
    first, second = make_listing(**fields), make_listing(**fields, source="kaspi")
    assert set(advert_keys(first)) & set(advert_keys(second))
