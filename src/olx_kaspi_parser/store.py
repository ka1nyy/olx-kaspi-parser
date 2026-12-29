"""SQLite persistence: listings, searches and sent alerts."""

from __future__ import annotations

import json
import sqlite3
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .models import Listing, SearchPlan

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    uid           TEXT PRIMARY KEY,
    data          TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    gone          INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS searches (
    id            INTEGER PRIMARY KEY,
    chat_id       INTEGER NOT NULL,
    plan          TEXT NOT NULL,
    active        INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    search_id  INTEGER NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
    uid        TEXT NOT NULL,
    price      INTEGER,
    sent_at    TEXT NOT NULL,
    PRIMARY KEY (search_id, uid)
);
"""


@dataclass(slots=True, frozen=True)
class SavedSearch:
    id: int
    chat_id: int
    plan: SearchPlan
    active: bool


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        # Faster, and lets the bot read while a scan writes. Another process creating the file
        # at this moment makes the switch fail; that process then does it for both.
        with suppress(sqlite3.OperationalError):
            self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    # -- listings -------------------------------------------------------------------------

    def upsert(self, listing: Listing) -> None:
        self.db.execute(
            "INSERT INTO listings (uid, data, last_seen) VALUES (?, ?, ?)"
            " ON CONFLICT (uid) DO UPDATE SET data = excluded.data,"
            " last_seen = excluded.last_seen, gone = 0",
            (
                listing.uid,
                json.dumps(asdict(listing), ensure_ascii=False),
                _now(),
            ),
        )

    def get(self, uid: str) -> Listing | None:
        row = self.db.execute("SELECT data FROM listings WHERE uid = ?", (uid,)).fetchone()
        return _decode_listing(row["data"]) if row else None

    def mark_gone(self, uid: str) -> None:
        self.db.execute("UPDATE listings SET gone = 1 WHERE uid = ?", (uid,))

    def recent(self, days: int = 30) -> list[Listing]:
        """Listings seen lately and not known to be gone, newest first."""
        since = (datetime.now(UTC) - timedelta(days=days)).isoformat()
        rows = self.db.execute(
            "SELECT data FROM listings WHERE gone = 0 AND last_seen >= ? ORDER BY last_seen DESC",
            (since,),
        )
        return [_decode_listing(row["data"]) for row in rows]

    # -- searches and alerts --------------------------------------------------------------

    def add_search(self, plan: SearchPlan, chat_id: int) -> int:
        cursor = self.db.execute(
            "INSERT INTO searches (chat_id, plan, created_at) VALUES (?, ?, ?)",
            (chat_id, plan.model_dump_json(), _now()),
        )
        return int(cursor.lastrowid or 0)

    def searches(self, chat_id: int | None = None) -> list[SavedSearch]:
        """All saved searches, or those of one chat."""
        rows = self.db.execute(
            "SELECT id, chat_id, plan, active FROM searches"
            " WHERE :chat IS NULL OR chat_id = :chat ORDER BY id",
            {"chat": chat_id},
        )
        return [
            SavedSearch(
                r["id"],
                r["chat_id"],
                SearchPlan.model_validate_json(r["plan"]),
                bool(r["active"]),
            )
            for r in rows
        ]

    def set_active(self, search_id: int, chat_id: int, active: bool) -> bool:
        cursor = self.db.execute(
            "UPDATE searches SET active = ? WHERE id = ? AND chat_id = ?",
            (int(active), search_id, chat_id),
        )
        return cursor.rowcount > 0

    def delete_search(self, search_id: int, chat_id: int) -> bool:
        cursor = self.db.execute(
            "DELETE FROM searches WHERE id = ? AND chat_id = ?", (search_id, chat_id)
        )
        return cursor.rowcount > 0

    def alerted_price(self, search_id: int, uid: str) -> tuple[bool, int | None]:
        """Whether this listing was already sent for the search, and at what price."""
        row = self.db.execute(
            "SELECT price FROM alerts WHERE search_id = ? AND uid = ?", (search_id, uid)
        ).fetchone()
        return row is not None, row["price"] if row else None

    def record_alert(self, search_id: int, listing: Listing) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO alerts (search_id, uid, price, sent_at) VALUES (?, ?, ?, ?)",
            (search_id, listing.uid, listing.price, _now()),
        )


def _decode_listing(raw: str) -> Listing:
    return Listing(**json.loads(raw))
