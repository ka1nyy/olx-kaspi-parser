"""Check a listing against a request. What the ad does not say is a question, not a failure."""

from __future__ import annotations

from .identity import Item, item, same_item
from .models import Assessment, Check, Criterion, Facts, Listing, SearchPlan, Verdict
from .words import stem, words

_BROKEN = Criterion(field="condition", value="broken", label="рабочее")


def wanted_item(plan: SearchPlan) -> Item:
    return item(plan.title)


def assess(plan: SearchPlan, listing: Listing, facts: Facts) -> Assessment:
    checks = [
        _check("item", plan.title, same_item(wanted_item(plan), listing)),
        _check("kind", "сама вещь", facts["kind"].value == "item"),
    ]
    if plan.exclude:
        named = {stem(word) for word in words(listing.title)}
        checks += [
            _check("kind", f"не {word}", named.isdisjoint(map(stem, words(word))))
            for word in plan.exclude
        ]
    if plan.min_price or plan.max_price:
        within = (
            None
            if listing.price is None
            else (plan.min_price or 0) <= listing.price <= (plan.max_price or listing.price)
        )
        checks.append(_check("price", "в бюджете", within))
    if plan.city:
        checks.append(
            _check("city", plan.city, listing.city == plan.city if listing.city else None)
        )
    if not any(c.field == "condition" for c in plan.criteria):
        checks.append(_check("condition", _BROKEN.label, facts["condition"].value != "broken"))
    checks.extend(check(criterion, facts) for criterion in plan.criteria)
    if any(c.state == "fail" for c in checks):
        verdict: Verdict = "reject"
    elif any(c.state == "unknown" for c in checks):
        verdict = "unknown"
    else:
        verdict = "match"
    return Assessment(verdict, tuple(checks))


def check(criterion: Criterion, facts: Facts) -> Check:
    fact = facts.get(criterion.field)
    if fact is None:
        return Check(criterion, "unknown")
    actual, expected = fact.value, criterion.value
    if criterion.op == "eq":
        ok = actual == expected
    elif criterion.op == "gte":
        ok = float(actual) >= float(expected)
    else:
        ok = float(actual) <= float(expected)
    return Check(criterion, "pass" if ok else "fail", actual)


def _check(field: str, label: str, answer: bool | None) -> Check:
    state = {True: "pass", False: "fail", None: "unknown"}[answer]
    return Check(Criterion(field=field, value=True, label=label), state)  # type: ignore[arg-type]
