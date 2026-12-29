# How it works

```mermaid
flowchart LR
    R[Request in Russian] --> C[Item, city, budget,<br/>requirements]
    S[Search pages<br/>Kaspi] --> P[Site parsers]
    O[OLX page<br/>you saved] --> P
    P --> A[Text reader<br/>kind, specs, condition]
    A --> I{The same item?}
    C --> I
    I --> M[Price model<br/>usual price and range]
    M --> D[Score 0-10]
    C --> D
    D --> V[Search page,<br/>Telegram, terminal]
```

Everything is computed on your computer. The text is read by rules and the price is estimated by a regression, both written here.

## The request

[`request`](../src/olx_kaspi_parser/request.py) reads the city, the budget («до 450 тыс», «100-150к», «от ста до двухсот тысяч»), memory («16/512»), battery, cycles, year, colour, condition and wishes such as «без ремонта» or «не битый». «iphone 13 или 14» becomes two searches. What is left is the name of the item and the search phrase. The understood request is always shown back.

Before that, [`typos`](../src/olx_kaspi_parser/typos.py) repairs slips: «самсунк», «айфoн» with a Latin letter, «fqajy 13» typed on the wrong keyboard layout. A word is corrected only towards the names and things the program knows, one mistake in a short word, two in a long one. The correction is shown and one click takes it back; a word in quotes is never touched.

[`tests/requests.txt`](../tests/requests.txt) holds about 200 invented requests with their meaning. The rules were tuned on them, so all of them pass, and other wording can still be misread. That is why the understood request is always shown back.

When a site finds nothing, the program asks again without what comes with the thing («с двумя джойстиками»), then without the sizes, then without the adjectives, and says so. The sizes are still compared with each ad, and a card whose ad does not mention what comes with the thing says «из объявления неясно, с двумя джойстиками ли это».

Kaspi also wants every word: on 30 December «фотоаппарат sony a6400» found 9 adverts and «sony a6400» 13, because "Sony a6400" is rarely titled «фотоаппарат». So when a search finds fewer than 12 adverts and names a model code, the brand and the model are asked as well, and the two answers are merged. This happens only when every word left out is a kind of thing that a model stands for («фотоаппарат», «пылесос», «монитор»): without «ноутбук», «rtx 4060» is a graphics card. What the shorter search brings goes through the same checks, so lenses, chargers and repair services found this way are still dropped.

An ad that contradicts a requirement is dropped. An ad that is silent stays, and the requirement becomes a question to the seller.

## Reading the ad

**What is it really?** [`kinds`](../src/olx_kaspi_parser/kinds.py): cases, parts, wanted ads, rentals, repair services and copies are posted among the things themselves and all look like bargains. A search for a case still finds cases. The first noun of a title is what is for sale: «багажник на велосипед» and «жернов кофемашины» are recognized by the preposition and by the genitive, without a list of parts.

**Is it the same item?** [`identity`](../src/olx_kaspi_parser/identity.py) compares names, not letters: «Айфон 13» is an iPhone 13, an iPhone 13 Pro is not, and «Canon R50 плюс объектив» is an R50 with a lens, not a model called Plus. What comes with the thing, «ps5 с дисководом», is asked about, not demanded. A brand that only the description names counts unless the title names another: «робот-пылесос Roborock, взяли дайсон» is not a Dyson. A title of the brand and the model code alone, "Sony a6400 kit", is a camera for «фотоаппарат sony a6400»; one that names another thing in Russian, «Объектив для Sony a6400», is not. [`sizes`](../src/olx_kaspi_parser/sizes.py) keeps «4/4», «205/55 R16» and «42 размер» whole, and an ad with another size of the same kind is dropped. If the ad does not say which model or size it is, the card says so.

**What does the seller state?** [`specs`](../src/olx_kaspi_parser/specs.py) reads the memory, battery, cycles, year, chip and graphics card, and [`topics`](../src/olx_kaspi_parser/topics.py) reads repairs, cracks, locks, the box, warranty and haggling. Each topic has phrases for yes and for no, in Russian and in common Kazakh wording, and the denial is cut out first: «без трещин» contains «трещин». Cracks and scratches are denied in lists, so [`denial`](../src/olx_kaspi_parser/denial.py) walks from the word along the list to its «без» or «нет»: «царапин, сколов, вмятин ничего нет» denies all three, «не тормозит, есть трещина» denies nothing. Every fact keeps the words it came from.

**What does a model code tell?** [`hardware`](../src/olx_kaspi_parser/hardware.py) knows that an ASUS FX507ZV4 is a 2022 laptop with an RTX 4060. It is used when the seller names neither, and the card marks it «по модели», so it is never mistaken for what the seller wrote.

The wordings these rules handle are shown by test cases on invented adverts, mostly in [`tests/test_reading.py`](../tests/test_reading.py), [`tests/test_kinds.py`](../tests/test_kinds.py) and [`tests/test_identity.py`](../tests/test_identity.py).

## The usual price

[`pricing`](../src/olx_kaspi_parser/pricing.py) explains the logarithm of the price by what the reader found and by the words of the title, with a Bayesian regression written in [`regression`](../src/olx_kaspi_parser/regression.py).

- **It starts from sensible effects.** [`traits`](../src/olx_kaspi_parser/traits.py) turns facts into numbers, each with a prior: twice the memory adds about 10%, a broken screen takes away a third, twice the diagonal of a television makes it about five times dearer, and the kilograms of a washing machine and the kilowatts of a generator count too. The ads at hand move these numbers, so a search with twenty ads already works. The rarer a word of the title, the more it may weigh (TF-IDF).
- **It does not guess how noisy prices are.** iPhones agree within a few percent, sofas do not. The regression is fitted with four settings, from strict to loose, and each is trusted as far as it predicted the sellers it did not see.
- **An ad cannot vouch for itself.** Each estimate is made without the seller's own ads. [`sellers`](../src/olx_kaspi_parser/sellers.py) counts one advert posted twice, and a shop that posts the same text under different titles, as one seller. Fewer than five sellers: no estimate.
- **Absurd prices do not pull it.** The fit is robust: a price of 1 tenge or a typo loses its weight.
- **Copies are compared with copies.** AirPods, Dyson, Nike and a few other brands are often sold as copies that do not say so. When the prices of such a thing fall into two groups far apart, [`copies`](../src/olx_kaspi_parser/copies.py) finds them with a mixture of two normal distributions, and each ad is compared within its own group. The cheaper group is marked «похоже на копию» with what the originals here ask, and it earns nothing for its price. When the originals are too few for an estimate, their cards give the same figure instead of a percentage: «оригиналов здесь мало для сравнения: 2 продавца, около 80 тыс. ₸».
- **It shows what the estimate is made of.** The effects multiply, so the difference from the price of such a thing with nothing notable is shared out in proportion to their logarithms (LMDI), and the shares add up exactly. The card names the largest, for example «Оценка: без особенностей 100 тыс. ₸, 256 ГБ +15%, меняли экран −10%, батарея 95% +4%». A title word that the memory or another number was read from counts with it, «16» of «16/512» with the memory, and a bare number, a letter or a unit stays in «остальное». So does a word that fewer than three sellers use: a share that rests on one or two adverts, «чехлом +30%», would read as a fact. The words of the search count as a part of the thing with nothing notable. The model keeps them, because leaving them out made the estimates worse, but «rtx4060 −9%» explains nothing in a search for an rtx 4060.
- **It says how sure it is.** The range is widened until about two thirds of the real asking prices fall inside. Whether prices differ too much is decided for a whole search, so that its cards agree: if the range is too wide for most of its offers, the program says so for all of them, shows no percentage and offers words that narrow the search ([`narrowing`](../src/olx_kaspi_parser/narrowing.py)): a word used by at least four sellers and avoided by four others, whose prices are much closer together than all of them. For lenses this is a line like «rf — около 500 тыс. ₸, 4 продавца»; on the page it is a button that searches again with the word.
- **Offers over your budget still tell the price.** Otherwise "usual" would always be below the budget.

Accuracy on Kaspi ads collected on 27 December 2026: 86 searches, of which the 68 with at least 12 sellers are counted. Each ad was estimated from the other sellers only. [`tools/accuracy.py`](../tools/accuracy.py) prints this table for any searches from the ads the program has saved on your computer. Below are 14 of the 68 rows and the totals.

| Search | Ads | Half within | 80% within | Inside the range | Median of the other sellers instead: half within | |
|---|---|---|---|---|---|---|
| iphone 13 | 26 | 9% | 16% | 69% | 12% | |
| ps5 | 40 | 9% | 21% | 72% | 7% | |
| airpods pro | 23 | 12% | 23% | 78% | 77% | |
| macbook air m2 | 28 | 13% | 24% | 68% | 18% | |
| lenovo legion | 34 | 14% | 37% | 68% | 71% | |
| nintendo switch | 35 | 17% | 41% | 66% | 32% | |
| apple watch se | 47 | 18% | 41% | 68% | 27% | |
| телевизор lg | 44 | 22% | 54% | 68% | 46% | |
| гитара yamaha | 45 | 33% | 93% | 69% | 30% | |
| самокат xiaomi | 76 | 35% | 114% | 68% | 59% | |
| монитор 144 | 49 | 46% | 121% | 69% | 67% | |
| скрипка | 45 | 47% | 132% | 67% | 79% | called vague |
| диван угловой | 44 | 74% | 176% | 64% | 111% | called vague |
| кофемашина delonghi | 27 | 122% | 187% | 59% | 94% | called vague |
| All 42 searches, not vague | 1,586 | 22% | 59% | 67% | 33% | |
| All 26 searches, vague | 1,113 | 67% | 179% | 65% | 86% | |

Two sellers of the same model with the same memory and condition differ by 19% in half of the 772 such pairs, so even a perfect estimate would miss by about 13% in half of the cases. Where one name means one thing, a plain median is about as good. The model helps where configurations, sizes or copies differ, and it knows when it does not know.

The settings and the list of facts were chosen on these same ads, and each was kept only if it lowered the error, so the table flatters the model somewhat. On 26 other searches made on 30 December, one result page each, 12 had enough sellers. They showed a few reading mistakes, which were fixed, but chose no setting of the model. Where prices agree (10 searches, 178 ads), half of the estimates were within 18% and 70% of the prices fell inside the range; a plain median of the other sellers was within 21%. In the other two, coffee machines and screwdrivers, the program said that prices differ too much.

## The score

[`scoring`](../src/olx_kaspi_parser/scoring.py) adds three parts.

| Part | Max | Rule |
|---|---|---|
| Price | 6 | 3 at the usual price, 5 at the cheap edge of the usual range. A probable copy gets nothing |
| Fit | 2 | Share of your requirements that are met; unknown ones count half |
| Description | 2 | The seller wrote something useful; everything you asked for is confirmed |

A price 45% or more below the usual one is capped at 5 points in total and marked as suspicious. A price five times lower belongs to another thing, a down payment or a placeholder, and is dropped.

When prices are vague, a low price says little and cheap junk would come first. There the price earns at most 2 points, smoothly, by where it stands in its own range, and the condition 2 more: what being new, boxed, cracked or repaired adds to the estimate. The bot sends nothing from such a search and suggests the narrowing words instead.

## Decisions

- **Rules for the text.** Rules are free, fast, work offline and can be tested. They miss unusual wording; a question to the seller covers that better than a guess.
- **Search pages first.** One request returns two dozen ads. Then only the eight most promising are opened for the full text.
- **Public pages, not internal APIs.** Kaspi's JSON is easier to read, but its `robots.txt` disallows it. The file is read before the first page of each site, and an address it disallows is never requested. While the page runs, a site that refused is not asked again, and one that asked to wait is not asked before the pause is over.
- **No tricks against bot protection.** OLX answers 403 to this client. The program does not disguise itself; it reads the page that you opened and saved. The bot leaves a site that refused alone for a day.
- **The search page is local.** It listens on your computer only and refuses requests that come from other websites.
- **SQLite and one process.** The ads of the last 30 days are kept, because they help to tell the price.

## Layout

```
src/olx_kaspi_parser/
  request.py       request -> item, city, budget, requirements
  typos.py  numerals.py  money.py  cities.py    parts of a request
  sources/         Kaspi and OLX pages -> listings
  saved.py         pages saved from a browser
  words.py         one spelling for «Айфон 13про» and "iPhone 13 Pro"
  kinds.py  specs.py  topics.py  reading.py    what an ad says
  denial.py  hardware.py     «ничего нет», processors, graphics cards, laptop codes
  identity.py  sizes.py      is it the same item, is it the same advert
  pricing.py       the usual price
  regression.py  traits.py  sellers.py     the regression, its inputs, who is one seller
  copies.py  narrowing.py   originals and copies, words that narrow a vague search
  matching.py  scoring.py    does it fit, how good is it
  report.py  questions.py  render.py    the card: page, Telegram, terminal
  pipeline.py      one scan from start to end
  web.py  bot.py  cli.py     three ways to use it
tools/accuracy.py  how good the usual price is on the ads you have read
```
