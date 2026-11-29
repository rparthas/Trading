"""Local JSON trade journal — reusable persistence for paper and manual entries."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

JOURNAL_PATH = Path(__file__).resolve().parent.parent / "data" / "journal" / "trades.json"


def load_journal() -> list[dict[str, Any]]:
    if not JOURNAL_PATH.exists():
        return []
    with JOURNAL_PATH.open() as handle:
        return json.load(handle)


def save_journal(entries: list[dict[str, Any]]) -> None:
    JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with JOURNAL_PATH.open("w") as handle:
        json.dump(entries, handle, indent=2, default=str)


def add_journal_entry(entries: list[dict[str, Any]], entry: dict[str, Any]) -> list[dict[str, Any]]:
    payload = dict(entry)
    payload.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))
    updated = [payload, *entries]
    save_journal(updated)
    return updated
