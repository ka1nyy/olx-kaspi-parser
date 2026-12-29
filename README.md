# OLX Kaspi Parser

Finds second-hand things in Kazakhstan that cost less than such things usually do, and tells you what is good, what is bad and what to ask the seller. Works with OLX.kz and Kaspi Obyavleniya.

[![CI](https://github.com/ka1nyy/olx-kaspi-parser/actions/workflows/ci.yml/badge.svg)](https://github.com/ka1nyy/olx-kaspi-parser/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

[По-русски](README.ru.md)

![The search page: a request in plain Russian and the cheapest matching laptops](docs/images/search.png)

*(Invented listings.)*

It started as a tool for finding a used MacBook. There is no account, no key and no paid service: everything is computed on your computer.

## Download

**Windows.** Download [olx-kaspi-parser-Windows.zip](https://github.com/ka1nyy/olx-kaspi-parser/releases/latest/download/olx-kaspi-parser-Windows.zip), unpack it and open `olx-kaspi-parser.exe`. The program is not signed, so Windows asks once: "More info", then "Run anyway".

**macOS and Linux.** Paste this into the terminal:

```bash
mkdir -p ~/olx-kaspi-parser && curl -L "https://github.com/ka1nyy/olx-kaspi-parser/releases/latest/download/olx-kaspi-parser-$(uname -s)-$(uname -m).tar.gz" | tar xz -C ~/olx-kaspi-parser && ~/olx-kaspi-parser/olx-kaspi-parser
```

The search page opens in your browser. Next time start it with `~/olx-kaspi-parser/olx-kaspi-parser`. Write the way you would tell a friend, in Russian: «iphone 13 128 в Алматы до 130 тыс, без ремонта», «macbook air m2 16/512, батарея от 85%», «детская коляска до 40 тыс».

## Reading a card

- **«на 36% дешевле обычного»** compares the price with what other sellers ask for the same thing with the same memory, battery and condition. On the bar, the light part is the usual range, where about two thirds of such ads fall, and the mark is this price.
- **«Оценка»** shows what that usual price is made of: the price of such a thing with nothing notable about it, then what the memory, battery, repairs or box add or take away.
- **«цены на такое очень разные»** means that different things are sold under these words. The card then names no discount, and the page offers words that narrow the search.
- **«похоже на копию»**: the brand is often copied and this price belongs to the cheap group. The card says what the originals here ask. When there are too few originals to compare, their cards say so and give the same figure.
- **+ − ?** are what the seller states, good and bad, and what to ask before you go.

Cards are sorted by a score out of 10: up to 6 for the price, 2 for meeting your requirements and 2 for a description that says enough and confirms what you asked for. The terminal prints it before each card.

## OLX: one extra click

Kaspi answers the program, so its ads appear by themselves. OLX refuses programs (HTTP 403) but not you:

1. On the search page, press the button "Открыть «…» на OLX".
2. Save the page that opens: Ctrl+S or ⌘S, into Downloads.

The program notices the file and adds its ads to the results. You can also drop the file onto the page.

## Telegram bot

The bot checks your searches every 30 minutes and sends each good offer once, and again if its price drops. It reads Kaspi only, for the reason above.

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. `git clone https://github.com/ka1nyy/olx-kaspi-parser && cd olx-kaspi-parser`, then `cp .env.example .env` and set `TELEGRAM_BOT_TOKEN`.
3. `docker compose up -d --build`, then send the bot `/start`. It answers with your chat id. Put that id in `TELEGRAM_ALLOWED_CHATS` and run the command again.

Then send it what you are looking for. `/list` shows your searches; `/scan 1`, `/pause 1`, `/resume 1` and `/delete 1` manage them.

It needs a computer that is always on. On [Railway](https://railway.com), create a project from your fork, add the two variables and `RAILWAY_RUN_UID=0`, and attach a volume at `/data`. Any server with Docker works too.

## In the terminal

```
$ olx-kaspi-parser search "macbook air m2 до 450 тыс, батарея от 85%" --limit 1
Ищу: macbook air m2 · до 450 000 ₸ · батарея от 85%

 9.0  MacBook Air M2, 16/512, полный комплект — 352 000 ₸
      Астана · obyavleniya.kaspi.kz · M2 · 16 ГБ / 512 ГБ · 88 циклов
      на 36% дешевле обычного, обычно 493–607 тыс. ₸
      Оценка: без особенностей 431 тыс. ₸, 512 ГБ +11%, 16 ГБ оперативной +5%, батарея 94% +5%, коробка +4%, остальное +2%
    + батарея 94%; без ремонта; с коробкой; полный комплект; есть чек или документы; без царапин; есть торг
    ? отвязан ли аккаунт; всё ли работает
      https://obyavleniya.kaspi.kz/a/1/

Просмотрено 12, подходит 5, показано 1.
OLX: сайт не отвечает программам (HTTP 403)
Откройте поиск в своём браузере, сохраните страницу и передайте её: --page ФАЙЛ
```

(Twelve invented adverts, the same as in the picture above.)

A saved page works here as well: `--page olx.html`. In a pipe the output is tab-separated.

## How it knows what is cheap

It does not compare a phone with the average phone. A price model looks at the memory, battery, year, condition, box, repairs and the words of the title, and estimates what such a thing is usually offered for. Then it shows the difference.

Checked on 2,699 Kaspi ads from 68 searches, always estimating an ad from the other sellers only. Half of the estimates for an iPhone 13, a PS5 or a MacBook Air were within 9–13% of the asking price, and over all searches where prices agree, within 22%. On 26 later searches that chose no setting of the model, the 10 with enough sellers and agreeing prices gave 18%. `tools/accuracy.py` repeats the check on the ads you have read.

Some words cover very different things: among the ads collected for the check, a «кофемашина» cost from 35 to 550 thousand. The program measures its own error on the ads it has read, and there it says «цены на такое очень разные» instead of inventing a discount, and suggests words that narrow the search.

It also reads the text. A case "for MacBook", a "куплю" ad, a repair service, a copy or a laptop for parts is not shown as a bargain.

These are asking prices, not sale prices. "Cheaper than usual" is a reason to look, not to pay.

The model, the numbers per item and the limits: [docs/how-it-works.md](docs/how-it-works.md).

## Limits

- OLX needs a saved page every time, and the bot reads Kaspi only.
- With fewer than five different sellers there is no estimate, only «мало похожих предложений». A shop that posts the same thing many times counts as one seller, so a search full of one shop's ads gets no estimate either.
- The text is read by rules. Unusual wording is missed, and then the card asks the seller instead of guessing.
- An ad that does not say clearly which model it is gets a warning and is left out of the estimate.

## Settings

None are needed for searching. Environment variables, if you want to change something:

| Variable | Default | |
|---|---|---|
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_CHATS` | | For the bot: its token and the chat ids that may use it |
| `PARSER_PAGES` | `3` | Result pages read per site |
| `PARSER_REQUEST_INTERVAL` | `1` | Seconds between requests to one site |
| `PARSER_SCAN_MINUTES` | `30` | How often the bot checks |
| `PARSER_ALERT_SCORE` | `6` | The lowest score, out of 10, that the bot sends |
| `PARSER_DB` | your data folder | Where the ads already read are kept |
| `PARSER_ADDRESS` | `127.0.0.1:8770` | Where the search page opens |
| `PARSER_NO_BROWSER` | `0` | `1` starts the search page without opening a browser |

The program follows each site's `robots.txt`, pauses between requests and stops when a site says no. It never pretends to be a browser.

## Development

You need [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/ka1nyy/olx-kaspi-parser && cd olx-kaspi-parser
uv sync --all-extras
uv run olx-kaspi-parser
uv run pytest
uv run ruff check . && uv run mypy
tools/build.sh                       # the download for your system, into dist/
```

Tests use invented listings and make no network calls. To add a site, subclass [`Source`](src/olx_kaspi_parser/sources/base.py): a search address, a card selector and a card parser.

A site changed its page and nothing is found? Please open an issue with the site and the date.

## License

[MIT](LICENSE)
