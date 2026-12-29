"""Runtime settings, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


def default_database() -> Path:
    """A file in the user's own data folder, wherever the program was started from."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    folder = base / "olx-kaspi-parser"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "parser.db"


@dataclass(frozen=True, slots=True)
class Settings:
    db_path: Path
    pages: int
    request_interval: float
    scan_minutes: int
    alert_score: float
    telegram_token: str
    allowed_chats: frozenset[int]
    address: tuple[str, int]
    open_browser: bool

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            db_path=_read("PARSER_DB", Path, "")
            if os.environ.get("PARSER_DB")
            else default_database(),
            pages=_read("PARSER_PAGES", _positive, "3"),
            request_interval=_read("PARSER_REQUEST_INTERVAL", float, "1"),
            scan_minutes=_read("PARSER_SCAN_MINUTES", _positive, "30"),
            alert_score=_read("PARSER_ALERT_SCORE", float, "6"),
            telegram_token=_read("TELEGRAM_BOT_TOKEN", str, ""),
            allowed_chats=_read("TELEGRAM_ALLOWED_CHATS", _ids, ""),
            address=_read("PARSER_ADDRESS", _address, "127.0.0.1:8770"),
            open_browser=_read("PARSER_NO_BROWSER", _flag, "0") is False,
        )


def _read[T](name: str, convert: Callable[[str], T], default: str) -> T:
    raw = os.environ.get(name) or default
    try:
        return convert(raw)
    except ValueError:
        raise ValueError(f"неверное значение {name}: {raw!r}") from None


def _positive(raw: str) -> int:
    if (value := int(raw)) < 1:
        raise ValueError
    return value


def _flag(raw: str) -> bool:
    return raw.lower() not in ("0", "false", "no")


def _address(raw: str) -> tuple[str, int]:
    host, _, port = raw.rpartition(":")
    return host or "127.0.0.1", int(port)


def _ids(raw: str) -> frozenset[int]:
    return frozenset(int(part) for part in raw.replace(",", " ").split())
