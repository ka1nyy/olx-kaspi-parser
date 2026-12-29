"""What the rules read from adverts. Every advert here is invented."""

import pytest

from olx_kaspi_parser.reading import read


def facts(make_listing, title="Телефон", description="", asked=(), **fields):
    listing = make_listing(title=title, description=description, **fields)
    return {name: fact.value for name, fact in read(listing, asked).items()}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("MacBook Air 8/256", {"ram_gb": 8, "storage_gb": 256}),
        ("MacBook M4/16GB/1TB", {"ram_gb": 16, "storage_gb": 1024, "chip": "m4"}),
        ("Samsung A54, память 256/8", {"ram_gb": 8, "storage_gb": 256}),
        ("Mac Studio 128/2TB", {"ram_gb": 128, "storage_gb": 2048}),
        ("Samsung S23 256 гб + SD 128 гб", {"storage_gb": 256}),
        ("iPhone 13 128 гб, sd нет", {"storage_gb": 128}),
        ("iPhone 13/128Gb", {"storage_gb": 128}),
        ("айфон 11 128 79 акб", {"storage_gb": 128, "battery": 79}),
        ("Озу 16 гб, SSD 512, HDD 1 тб", {"ram_gb": 16, "storage_gb": 512}),
        ("макбук, акб 87%, 143 цикла, 2022 года", {"battery": 87, "cycles": 143, "year": 2022}),
        ("Legion 16 / 32 Гб / SSD 1000 Гб", {"ram_gb": 32, "storage_gb": 1024}),
        ('MacBook Pro 14" M1 Pro', {"screen": 14, "chip": "m1 pro"}),
        ("ПК RTX 3060 12GB / 16GB ОЗУ", {"gpu": "rtx3060", "ram_gb": 16}),
        ("ASUS RTX4060 16GB/512GB", {"gpu": "rtx4060", "ram_gb": 16, "storage_gb": 512}),
        ("Айпад 9 поколения, 64 гб", {"generation": 9, "storage_gb": 64}),
        ("Планшет, память 255 гб", {"storage_gb": 256}),
        ("Телевизор LG 43UQ75006LF", {"diagonal": 43}),
        ("Телевизор Samsung, диагональ 139 см", {"diagonal": 55}),
        ("Стиральная машина, загрузка 7,5 кг", {"kilograms": 7.5}),
        ("Генератор бензиновый 5,5 кВт", {"kilowatts": 5.5}),
        ("Redmi Note 12, хранилище 21,7 ГБ/128 ГБ", {"storage_gb": 128}),
    ],
)
def test_specs(make_listing, text, expected):
    found = facts(make_listing, text)
    assert {name: found.get(name) for name in expected} == expected


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Видеокарта RTX 3060 12gb", "ram_gb"),
        ("Диск M.2 SSD", "chip"),
        ("MacBook Air, обмен на Asus 32 гб / 1 тб", "storage_gb"),
        ("Приставка, sd-карта 256 гб", "storage_gb"),
        ("Приставка прошита, СД 256 Гб, чехол", "storage_gb"),
        ("Дополнительно сд карта на 256 гигабайт", "storage_gb"),
        ("Скидка 50%", "battery"),
        ("Часы Apple Watch, батарея держит, 49 мм", "battery"),
        ("Видеокарта, 75 градусов, батареек нет", "battery"),
        ("Айфон, зарядка идёт до 80%", "battery"),
        ("Ноутбук на Intel 8-го поколения", "generation"),
        ("Телефон, гарантия до 3 мая 2027", "year"),
        ("Самокат Kugoo M4 Pro", "chip"),
        ("iPhone 13 128/256, есть оба", "ram_gb"),
        ("Redmi Note 12, обновление безопасности 2026-08-01", "storage_gb"),
        ("Redmi Note 12, обновление безопасности 2026-08-01", "year"),
    ],
)
def test_numbers_that_describe_something_else(make_listing, text, name):
    assert name not in facts(make_listing, text)


@pytest.mark.parametrize(
    ("text", "topic", "value"),
    [
        ("Без трещин и сколов", "cracked", False),
        ("Экран разбит", "cracked", True),
        ("Трещина на экране", "screen_broken", True),
        ("Трещина на корпусе", "screen_broken", None),
        ("Экранда жарық жоқ", "cracked", False),
        ("Без царапин, потертостей и вмятин", "scratches", False),
        ("Есть небольшие царапины", "scratches", True),
        ("Не вскрывался, в ремонте не был", "repaired", False),
        ("Был в ремонте", "repaired", True),
        ("Менялся дисплей на оригинал", "screen_replaced", True),
        ("Нужна замена батареи", "faulty", True),
        ("Аккумулятор заменен на новый", "battery_replaced", True),
        ("Все работает отлично", "faulty", False),
        ("Не работает фейс айди", "faulty", True),
        ("Коробки и чека нет", "box", False),
        ("Без ремонта, без царапин Коробка есть", "box", True),
        ("Айклауд чистый", "locked", False),
        ("Заблокирован, забыл пароль", "locked", True),
        ("Торга и рассрочки нет", "bargain", False),
        ("Торг уместен", "bargain", True),
        ("Угловая часть меняется", "exchange", None),
        ("Не тормозит, но на крышке есть трещина и царапина", "cracked", True),
        ("Не тормозит, но на крышке есть трещина и царапина", "scratches", True),
        ("Не битый, трещин нет", "cracked", False),
        ("Царапин, сколов, вмятин ничего нет", "scratches", False),
        ("Царапин нет, есть скол на углу", "cracked", True),
        ("Царапин нет, есть скол на углу", "scratches", False),
        ("Без каких-либо царапин и следов использования", "scratches", False),
        ("Есть царапины, трещин нет", "scratches", True),
        ("Есть царапины, трещин нет", "cracked", False),
        ("Звоните, скажу сколько стоит. Есть несколько чехлов", "cracked", None),
        ("Сызаттар мен жарықтар жоқ", "scratches", False),
        ("Скольжение хорошее", "cracked", None),
        ("Не тупит, не глючит", "faulty", False),
        ("Кнопка тупит", "faulty", True),
        ("Акб ауыстырылмаған", "battery_replaced", False),
        ("Экран ауыстырылған", "screen_replaced", True),
        ("Менялся только дисплей", "screen_replaced", True),
        ("В ремонте не был, не восстановленный", "repaired", False),
        ("Торг жок", "bargain", False),
        ("Скидки нет, цена твёрдая", "bargain", False),
        ("Полный комплект", "complete", True),
        ("Полный комплект", "box", None),
        ("Комплект неполный: не полный комплект зарядки", "complete", False),
        ("Продаю срочно", "warranty", None),
        ("Шуруповёрт аккумуляторный, новый", "battery_replaced", None),
        ("В хорошем, рабочем состоянии", "faulty", False),
        ("Не в рабочем состоянии", "faulty", True),
        ("В нерабочем состоянии", "faulty", True),
        ("Куртка с накладными карманами", "receipt", None),
        ("Есть накладная из магазина", "receipt", True),
    ],
)
def test_topics(make_listing, text, topic, value):
    assert facts(make_listing, description=text).get(topic) is value


def test_a_fact_keeps_the_words_it_came_from(make_listing):
    listing = make_listing(description="В целом норм, кнопка громкости не работает иногда")
    assert "громкости не работает" in read(listing)["faulty"].quote


@pytest.mark.parametrize(
    ("description", "field", "condition"),
    [
        ("Новый, запечатанный", "", "new"),
        ("Как новый", "", "used"),
        ("Пользовались год", "Новый", "used"),
        ("Не использовался", "", "new"),
        ("Продам", "Новый", "new"),
        ("Продам", "Б/у", "used"),
        ("На запчасти", "Б/у", "broken"),
        ("Привязан к чужому айклауд", "Б/у", "broken"),
        ("Почти новый", "", "used"),
        ("Абсолютно новая, в упаковке", "Б/у", "new"),
        ("Поставил новый аккумулятор", "", "used"),
        ("Работает. Если телефон не включается, несите нам", "Б/у", "used"),
    ],
)
def test_condition(make_listing, description, field, condition):
    found = facts(make_listing, description=description, condition=field)
    assert found["condition"] == condition


def test_the_title_outweighs_a_list_of_what_a_shop_sells(make_listing):
    found = facts(make_listing, "iPhone 14 256gb", "В наличии от iPhone 11 до iPhone 16 2tb")
    assert found["storage_gb"] == 256


def test_keywords_at_the_end_of_an_ad_are_not_read(make_listing):
    keywords = ", ".join(f"rtx {number}0, ssd {number} гб" for number in range(300, 310))
    found = facts(make_listing, "Материнская плата", f"Рабочая, {keywords}")
    assert "gpu" not in found and "storage_gb" not in found
