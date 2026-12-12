"""Local JSON trade journal — reusable persistence for paper and manual entries."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

JOURNAL_PATH = Path(__file__).resolve().parent.parent / "data" / "journal" / "trades.json"
REJECTION_PATH = JOURNAL_PATH.with_name("rejections.json")
_JOURNAL_LOCK = threading.RLock()


def load_journal() -> list[dict[str, Any]]:
    if not JOURNAL_PATH.exists():
        return []
    with JOURNAL_PATH.open() as handle:
        return json.load(handle)


def save_journal(entries: list[dict[str, Any]]) -> None:
    with _JOURNAL_LOCK:
        JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = JOURNAL_PATH.with_suffix(JOURNAL_PATH.suffix + ".tmp")
        with tmp_path.open("w") as handle:
            json.dump(entries, handle, indent=2, default=str)
        os.replace(tmp_path, JOURNAL_PATH)


def record_paper_rejection(symbol: str, direction: str, reason: str) -> None:
    with _JOURNAL_LOCK:
        REJECTION_PATH.parent.mkdir(parents=True, exist_ok=True)
        prior = json.loads(REJECTION_PATH.read_text()) if REJECTION_PATH.exists() else []
        prior.append({"symbol": symbol, "direction": direction, "reason": reason,
                      "rejected_at": datetime.now().isoformat(timespec="seconds")})
        tmp_path = REJECTION_PATH.with_suffix(REJECTION_PATH.suffix + ".tmp")
        tmp_path.write_text(json.dumps(prior, indent=2))
        os.replace(tmp_path, REJECTION_PATH)


def add_journal_entry(entries: list[dict[str, Any]], entry: dict[str, Any]) -> list[dict[str, Any]]:
    payload = dict(entry)
    payload.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))
    updated = [payload, *entries]
    save_journal(updated)
    return updated
