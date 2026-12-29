from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from olx_kaspi_parser.models import SearchPlan
from olx_kaspi_parser.store import Store

PLAN = SearchPlan(title="macbook")


def test_listing_round_trip(store, make_listing):
    listing = make_listing(description="Описание", condition="Б/у", detail_complete=False)
    store.upsert(listing)
    assert store.get(listing.uid) == listing
    assert store.get("olx:404") is None


def test_recent_listings_leave_out_removed_and_old_ones(store, make_listing):
    fresh, removed, old = make_listing(), make_listing(), make_listing()
    for listing in (fresh, removed, old):
        store.upsert(listing)
    store.mark_gone(removed.uid)
    store.db.execute("UPDATE listings SET last_seen = '2020-01-01' WHERE uid = ?", (old.uid,))
    assert store.recent() == [fresh]
    store.upsert(removed)
    assert len(store.recent()) == 2


def test_a_new_database_can_be_opened_several_times_at_once(tmp_path, make_listing):
    listings = [make_listing() for _ in range(8)]

    def save(listing):
        store = Store(tmp_path / "new.db")
        store.upsert(listing)
        store.close()

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(save, listings))
    store = Store(tmp_path / "new.db")
    assert len(store.recent()) == 8
    store.close()


def test_searches_belong_to_their_chat(store):
    mine, other = store.add_search(PLAN, 1), store.add_search(PLAN, 2)
    assert [s.id for s in store.searches(1)] == [mine]
    assert [s.id for s in store.searches()] == [mine, other]
    assert not store.set_active(other, 1, False)
    assert not store.delete_search(other, 1)
    assert store.set_active(mine, 1, False)
    assert not store.searches(1)[0].active
    assert store.delete_search(mine, 1) and store.searches(1) == []


def test_alerts_remember_the_last_sent_price(store, make_listing):
    search = store.add_search(PLAN, 1)
    listing = make_listing(price=300_000)
    assert store.alerted_price(search, listing.uid) == (False, None)
    store.record_alert(search, listing)
    store.record_alert(search, replace(listing, price=280_000))
    assert store.alerted_price(search, listing.uid) == (True, 280_000)
