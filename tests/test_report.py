from dataclasses import replace

import pytest

from olx_kaspi_parser.matching import assess
from olx_kaspi_parser.models import Evaluation, SearchPlan, Usual
from olx_kaspi_parser.narrowing import Narrower
from olx_kaspi_parser.reading import read
from olx_kaspi_parser.render import telegram, terminal
from olx_kaspi_parser.report import card, money, narrower, price_range, rounded
from olx_kaspi_parser.scoring import score
from olx_kaspi_parser.words import words

PLAN = SearchPlan(title="macbook air m2", max_price=450_000)
USUAL = Usual(price=400_000, low=340_000, high=470_000, sellers=9)
VAGUE = Usual(price=400_000, low=150_000, high=900_000, sellers=9)


@pytest.fixture
def evaluate(make_listing):
    def factory(usual=USUAL, plan=PLAN, **fields):
        listing = make_listing(**fields)
        facts = read(listing, words(plan.title))
        assessment = assess(plan, listing, facts)
        return Evaluation(listing, facts, assessment, usual, score(listing, assessment, usual))

    return factory


@pytest.mark.parametrize(
    ("price", "usual", "verdict"),
    [
        (300_000, USUAL, "на 25% дешевле обычного"),
        (440_000, USUAL, "на 10% дороже обычного"),
        (398_000, USUAL, "обычная цена"),
        (300_000, None, "мало похожих предложений для сравнения"),
        (300_000, VAGUE, "цены на такое очень разные, сравните модели"),
    ],
)
def test_verdict(evaluate, price, usual, verdict):
    assert card(evaluate(usual, price=price)).verdict == verdict


def test_a_probable_copy_is_named_and_compared_with_copies(evaluate):
    offer = card(evaluate(replace(USUAL, original=900_000), price=300_000))
    assert offer.verdict == "похоже на копию: оригиналы здесь около 900 тыс. ₸"
    assert offer.usual == "копии 340–470 тыс. ₸" and offer.percent is None


def test_originals_too_few_to_compare_cite_what_the_copies_cite(evaluate):
    few = Usual(price=900_000, low=900_000, high=900_000, sellers=3, few=True)
    offer = card(evaluate(few, price=800_000))
    assert offer.verdict == "оригиналов здесь мало для сравнения: 3 продавца, около 900 тыс. ₸"
    assert offer.percent is None and offer.usual == "" and offer.why == []


def test_the_usual_price_is_explained(evaluate):
    reasons = (("storage", 0.12), ("cracked", -0.05), ("word:midnight", 0.02), ("box", 0.004))
    usual = replace(USUAL, price=432_000, base=400_000, reasons=reasons)
    title, description = "MacBook Air M2 Midnight", "512 гб, есть трещина, коробка"
    assert card(evaluate(usual, title=title, description=description)).why == [
        "без особенностей 400 тыс. ₸",
        "512 ГБ +12%",
        "трещины или сколы −5%",
        "«midnight» в названии +2%",
        "остальное −1%",
    ]
    shown = terminal(evaluate(usual, title=title, description=description)).plain
    assert "Оценка: без особенностей 400 тыс. ₸, 512 ГБ +12%" in shown
    assert card(evaluate(replace(usual, low=150_000, high=900_000))).why == []


def test_title_words_that_tell_nothing_stay_in_the_rest(evaluate):
    reasons = (("word:к", -0.10), ("word:mm", 0.08), ("word:oled", 0.05), ("word:55", 0.04))
    usual = replace(USUAL, price=480_000, base=400_000, reasons=reasons)
    title = "Телевизор 55 4К OLED 1400 mm"
    assert card(evaluate(usual, title=title)).why == [
        "без особенностей 400 тыс. ₸",
        "«oled» в названии +5%",
        "остальное +15%",
    ]


def test_a_title_word_counts_with_the_fact_read_from_it(evaluate):
    reasons = (("ram", 0.15), ("word:16", -0.10), ("storage", 0.11))
    usual = replace(USUAL, price=464_000, base=400_000, reasons=reasons)
    assert card(evaluate(usual, title="MacBook Air M2, 16/512")).why == [
        "без особенностей 400 тыс. ₸",
        "512 ГБ +11%",
        "16 ГБ оперативной +5%",
    ]


def test_a_card_tells_pros_cons_and_what_to_ask(evaluate):
    description = "16/512, батарея 91%, 120 циклов, с коробкой, без ремонта. Есть царапины. Торг."
    offer = card(evaluate(description=description))
    assert offer.specs == "M2 · 16 ГБ / 512 ГБ · 120 циклов"
    assert {"батарея 91%", "без ремонта", "с коробкой", "есть торг"} <= set(offer.good)
    assert offer.bad == ["есть царапины"]
    assert offer.ask == ["отвязан ли аккаунт", "всё ли работает", "есть ли чек или документы"]


def test_a_card_warns_about_an_unlikely_price_and_an_unclear_model(evaluate):
    assert "не платите заранее" in card(evaluate(price=200_000)).warnings[0]
    assert "та ли это модель" in card(evaluate(title="MacBook Air")).warnings[0]


def test_the_model_is_doubted_only_when_one_was_asked_for(evaluate):
    offer = card(evaluate(plan=SearchPlan(title="детская коляска"), title="Коляска"))
    assert "из объявления неясно, та ли это вещь" in offer.warnings
    offer = card(evaluate(plan=SearchPlan(title="скрипка 3/4"), title="Скрипка"))
    assert "из объявления неясно, тот ли это размер" in offer.warnings
    offer = card(evaluate(plan=SearchPlan(title="детская коляска 3 в 1"), title="Коляска 3 в 1"))
    assert "из объявления неясно, та ли это вещь" in offer.warnings
    offer = card(evaluate(plan=SearchPlan(title="ps5 с дисководом"), title="PlayStation 5 Slim"))
    assert "из объявления неясно, с дисководом ли это" in offer.warnings


@pytest.mark.parametrize(
    ("title", "description", "asked"),
    [
        ("Айфон 13", "Акб 90%", ["отвязан ли аккаунт", "был ли в ремонте", "всё ли работает"]),
        ("Samsung A54", "", ["отвязан ли аккаунт", "был ли в ремонте", "всё ли работает"]),
        ("Холодильник Samsung", "Проверка при вас, 4 года", ["был ли в ремонте"]),
        ("Скрипка 4/4", "Есть трещина", ["держит ли строй"]),
        ("Скоростной велосипед", "Продам", ["на какой рост рама"]),
        ("Угловой диван", "Без пятен и запаха, 240х160", ["разбирается ли для перевозки"]),
        ("ASUS TUF, RTX 4060", "", ["всё ли работает", "на сколько хватает батареи"]),
        ("Видеокарта RTX 3060", "В майнинге не была", ["вскрывали ли, меняли ли термопасту"]),
        ("Сумка для ноутбука", "", ["оригинал ли это, можно ли проверить", "какой размер"]),
        ("Кроссовки", "Новые, 42 размер", ["оригинал ли это, можно ли проверить"]),
        ("Микроволновка", "Новая, в упаковке", ["есть ли гарантия"]),
        ("Детская книга", "Новая", ["есть ли чек или документы"]),
    ],
)
def test_questions_fit_the_thing(evaluate, title, description, asked):
    offer = card(evaluate(plan=SearchPlan(title=title), title=title, description=description))
    assert offer.ask[: len(asked)] == asked


def test_what_a_model_code_tells_is_marked(evaluate):
    specs = card(evaluate(title="ASUS TUF FX507ZV4")).specs
    assert specs == "RTX 4060 (по модели) · 2022 г. (по модели)"
    assert (
        card(evaluate(title="Ноутбук i5-1335U, RTX 4050")).specs == "RTX 4050 · процессор 2023 г."
    )


@pytest.mark.parametrize(
    ("number", "text"), [(21, "21 цикл"), (143, "143 цикла"), (112, "112 циклов")]
)
def test_russian_plurals(evaluate, number, text):
    assert card(evaluate(description=f"{number} циклов")).specs.endswith(text)


def test_messages_are_escaped(evaluate):
    evaluation = evaluate(title="MacBook Air M2 <b>& [red]", price=300_000)
    message = telegram(evaluation, previous_price=320_000)
    assert "MacBook Air M2 &lt;b&gt;&amp; [red]" in message
    assert "<b>300 000 ₸</b> (было 320 000 ₸)" in message
    assert "MacBook Air M2 <b>& [red] — 300 000 ₸" in terminal(evaluation).plain


def test_numbers():
    assert money(1_250_000) == "1 250 000 ₸" and money(None) == "цена не указана"
    assert rounded(1_250_000) == "1,2 млн ₸" and rounded(71_400) == "71 тыс. ₸"
    assert narrower(Narrower("rf", 500_000, 4)) == "rf — около 500 тыс. ₸, 4 продавца"
    assert price_range(262_400, 341_000) == "262–341 тыс. ₸"
    assert price_range(1_200_000, 1_540_000) == "1,2–1,5 млн ₸"
    assert price_range(3_400, 9_000) == "3,4–9 тыс. ₸"
