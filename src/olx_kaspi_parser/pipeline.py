"""One scan of one search: collect -> compare with the request -> price -> score.

Search cards are read first. Then the full pages of the most promising offers are opened, which
takes a second each, and everything is judged again with what they say.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping
from dataclasses import dataclass, field

from .identity import advert_keys, same_item
from .matching import assess, wanted_item
from .models import SITES, Evaluation, Facts, Listing, SearchPlan, SourceName
from .narrowing import Narrower, narrowers
from .pricing import Offer, usual_prices
from .reading import read
from .request import model_only, wider
from .scoring import another_thing, score
from .sources import Blocked, Gone, RateLimited, Source, SourceError
from .store import Store
from .words import words

DETAILS = 8  # full pages opened per scan
_FEW = 12  # adverts found by a search, half a page; fewer, and the model alone is asked too
_CARD_PREVIEW = 80  # characters of a description that a search card certainly shows


@dataclass(slots=True)
class ScanReport:
    evaluations: list[Evaluation] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    blocked: set[SourceName] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)  # what was done differently from the request
    narrowers: list[Narrower] = field(default_factory=list)  # when prices differ too much

    @classmethod
    def merged(cls, reports: Iterable[ScanReport]) -> ScanReport:
        """Several searches as one: an advert found twice counts where it fits better."""
        whole = cls()
        best: dict[str, Evaluation] = {}
        for report in reports:
            whole.errors += [error for error in report.errors if error not in whole.errors]
            whole.notes += [note for note in report.notes if note not in whole.notes]
            whole.blocked |= report.blocked
            named = {narrower.word for narrower in whole.narrowers}
            whole.narrowers += [n for n in report.narrowers if n.word not in named]
            for evaluation in report.evaluations:
                other = best.get(evaluation.listing.uid)
                if other is None or _rank(evaluation) > _rank(other):
                    best[evaluation.listing.uid] = evaluation
        whole.evaluations = sorted(best.values(), key=lambda e: e.score.value, reverse=True)
        return whole

    @property
    def suitable(self) -> list[Evaluation]:
        """What fits the request, best first; an advert posted twice is shown once."""
        seen: set[Hashable] = set()
        result = []
        for evaluation in self.evaluations:
            if evaluation.assessment.verdict == "reject":
                continue
            keys = advert_keys(evaluation.listing)
            if seen.isdisjoint(keys):
                result.append(evaluation)
            seen.update(keys)
        return result


class Scanner:
    def __init__(
        self,
        store: Store,
        sources: Mapping[SourceName, Source],
        pages: int = 3,
        details: int = DETAILS,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self.store = store
        self.sources = sources
        self.pages = pages
        self.details = details
        self.progress = progress

    def scan(self, plan: SearchPlan, saved: Iterable[Listing] = ()) -> ScanReport:
        """Search the plan's marketplaces; `saved` adds listings read from saved pages."""
        report = ScanReport()
        listings = {item.uid: item for item in saved}
        self._collect(plan, listings, report)
        for uid, card in listings.items():
            listings[uid] = self._stored(card)

        asked = words(plan.title)
        earlier = self._earlier(plan, listings, asked)
        report.evaluations, report.narrowers = _evaluate(plan, listings.values(), earlier, asked)
        if self._open_best(plan, report, listings):
            report.evaluations, report.narrowers = _evaluate(
                plan, listings.values(), earlier, asked
            )
        for listing in listings.values():
            self.store.upsert(listing)
        return report

    # -- collecting ---------------------------------------------------------------------------

    def _collect(self, plan: SearchPlan, found: dict[str, Listing], report: ScanReport) -> None:
        for name in plan.sources:
            self.progress(f"читаю {SITES[name]}")
            try:
                self._search(name, plan, found, report)
            except (Blocked, RateLimited) as exc:
                # The site said stop: no further requests to it in this scan.
                report.errors.append(str(exc))
                report.blocked.add(name)

    def _search(
        self, name: SourceName, plan: SearchPlan, found: dict[str, Listing], report: ScanReport
    ) -> None:
        """Ask in the words of the request; when nothing is there, in fewer words. When little
        is there and the request names a model, ask for the brand and the model alone as well:
        Kaspi wants every word, and "Sony a6400" is not titled «фотоаппарат». What else that
        brings is sorted out by the same checks as everything."""
        errors = len(report.errors)
        listings: list[Listing] = []
        for phrase in (plan.title, *wider(plan.title)):
            listings = self._read_pages(self.sources[name], phrase, plan.city, report)
            if phrase != plan.title:
                report.notes.append(
                    f"{SITES[name]}: по словам «{plan.title}» ничего нет, поискал «{phrase}»"
                )
            if listings or len(report.errors) > errors:
                break
        model = model_only(plan.title)
        if model and len(listings) < _FEW and len(report.errors) == errors:
            more = self._read_pages(self.sources[name], model, plan.city, report)
            if new := {item.uid for item in more} - {item.uid for item in listings}:
                report.notes.append(
                    f"{SITES[name]}: по словам «{plan.title}» нашлось мало, "
                    f"поискал и «{model}»: ещё {len(new)}"
                )
            listings += more
        for listing in listings:
            found.setdefault(listing.uid, listing)

    def _read_pages(
        self, source: Source, phrase: str, city: str, report: ScanReport
    ) -> list[Listing]:
        listings: list[Listing] = []
        for number in range(1, self.pages + 1):
            try:
                page = source.search(phrase, number, city)
            except (Blocked, RateLimited):
                raise
            except Gone:  # how some sites answer a search without results
                break
            except SourceError as exc:
                report.errors.append(str(exc))
                break
            report.errors.extend(page.warnings)
            listings += page.listings
            if not page.has_next:
                break
        return listings

    def _stored(self, card: Listing) -> Listing:
        """The full listing from an earlier scan, when the card has not changed since."""
        if card.detail_complete:
            return card
        stored = self.store.get(card.uid)
        return stored if stored and stored.detail_complete and _same_card(stored, card) else card

    def _earlier(
        self, plan: SearchPlan, current: Mapping[str, Listing], asked: list[str]
    ) -> list[Offer]:
        """Offers of the same item seen in the last weeks: they tell the price as well."""
        wanted = wanted_item(plan)
        return [
            Offer(listing, facts)
            for listing in self.store.recent()
            if listing.uid not in current and same_item(wanted, listing)
            if (facts := read(listing, asked))["kind"].value == "item"
        ]

    def _open_best(self, plan: SearchPlan, report: ScanReport, listings: dict[str, Listing]) -> int:
        opened = 0
        for evaluation in report.suitable:
            listing = evaluation.listing
            if opened >= self.details:
                break
            if listing.detail_complete or listing.source not in plan.sources:
                continue
            opened += 1
            self.progress(f"открываю объявления: {opened}")
            try:
                listings[listing.uid] = self.sources[listing.source].detail(listing)
            except Gone:
                self.store.mark_gone(listing.uid)
                del listings[listing.uid]
            except (Blocked, RateLimited) as exc:
                report.errors.append(str(exc))
                break
            except SourceError as exc:
                report.errors.append(str(exc))
        return opened


def _evaluate(
    plan: SearchPlan, listings: Iterable[Listing], earlier: list[Offer], asked: list[str]
) -> tuple[list[Evaluation], list[Narrower]]:
    """Every listing judged, best first, and the words that would narrow a vague search."""
    read_now: list[tuple[Listing, Facts]] = [(item, read(item, asked)) for item in listings]
    wanted = wanted_item(plan)
    same = [
        Offer(item, facts)
        for item, facts in read_now
        if facts["kind"].value == "item" and same_item(wanted, item)
    ]
    offers = [*same, *earlier]
    usual = usual_prices(offers, asked)
    evaluations = []
    for item, facts in read_now:
        price = usual.get(item.uid)
        if another_thing(item, price):
            facts = {**facts, "kind": type(facts["kind"])("accessory", "цена")}
        assessment = assess(plan, item, facts)
        evaluations.append(
            Evaluation(item, facts, assessment, price, score(item, assessment, price))
        )
    best = sorted(evaluations, key=lambda e: e.score.value, reverse=True)
    return best, narrowers(offers, usual, asked)


def _rank(evaluation: Evaluation) -> tuple[bool, float]:
    return evaluation.assessment.verdict != "reject", evaluation.score.value


def _same_card(stored: Listing, card: Listing) -> bool:
    """Compare with the start of the description: cards cut long ones off."""
    return (stored.title, stored.price) == (card.title, card.price) and (
        stored.description.startswith(card.description[:_CARD_PREVIEW])
    )
