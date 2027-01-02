"""Local JSON trade journal — reusable persistence for paper and manual entries."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

JOURNAL_PATH = Path(__file__).resolve().parent.parent / "data" / "journal" / "trades.json"
REJECTION_PATH = JOURNAL_PATH.with_name("rejections.json")
_JOURNAL_LOCK = threading.RLock()


def _get_db():
    from data.db import get_db
    return get_db()


def load_journal_from_db() -> list[dict[str, Any]]:
    """Load the authoritative paper journal from SQLite."""
    _get_db().init_schema()
    with _get_db().transaction() as conn:
        rows = conn.execute(
            "SELECT record_json FROM paper_journal_entries ORDER BY ordinal, id"
        ).fetchall()
    return [json.loads(row[0]) for row in rows]


def _seed_journal_from_positions() -> None:
    """Seed journal entries from existing positions table when journal is empty."""
    db = _get_db()
    try:
        with db.transaction() as conn:
            positions = conn.execute(
                """SELECT p.id, p.symbol, p.direction, p.entry_date, p.entry_price,
                          p.stop, p.target, p.shares, p.max_holding_days,
                          p.created_at, p.exit_date, p.exit_price, p.exit_reason,
                          p.realized_pnl
                   FROM positions p JOIN portfolios pf ON pf.id = p.portfolio_id
                   WHERE (pf.id = 'primary-paper'
                          OR lower(pf.name) IN ('primary paper', 'primary-paper'))
                   ORDER BY p.entry_date DESC, p.id"""
            ).fetchall()
    except sqlite3.OperationalError as exc:
        # Older or standalone databases may not contain the positions schema.
        if "no such table" in str(exc).lower():
            return
        raise

    entries = []
    for pos in positions:
        entry = {
            "id": pos["id"],
            "type": "paper",
            "status": "closed" if pos["exit_date"] else "open",
            "symbol": pos["symbol"],
            "direction": pos["direction"],
            "entry": float(pos["entry_price"]),
            "stop": float(pos["stop"]),
            "target": float(pos["target"]),
            "shares": pos["shares"],
            "trade_date": pos["entry_date"],
            "max_holding_days": pos["max_holding_days"],
            "created_at": pos["created_at"],
        }
        if pos["exit_date"]:
            entry.update({
                "exit_date": pos["exit_date"],
                "exit_price": float(pos["exit_price"]) if pos["exit_price"] is not None else None,
                "exit_reason": pos["exit_reason"],
                "pnl": float(pos["realized_pnl"]) if pos["realized_pnl"] is not None else None,
            })
        entries.append(entry)

    if not entries:
        return

    # Recheck and insert atomically in case another process seeded first.
    with db.transaction(immediate=True) as conn:
        count = conn.execute("SELECT COUNT(*) FROM paper_journal_entries").fetchone()[0]
        if count:
            return
        for ordinal, entry in enumerate(entries):
            conn.execute(
                "INSERT INTO paper_journal_entries (id, ordinal, record_json) VALUES (?, ?, ?)",
                (entry["id"], ordinal, json.dumps(entry, default=str, separators=(",", ":"))),
            )


def _migrate_legacy_cache_if_needed() -> None:
    """Import a valid legacy JSON journal or seed from positions when SQLite has no journal rows."""
    db = _get_db()
    with db.transaction() as conn:
        count = conn.execute("SELECT COUNT(*) FROM paper_journal_entries").fetchone()[0]
    if count:
        return
    if JOURNAL_PATH.exists():
        try:
            with JOURNAL_PATH.open() as handle:
                legacy = json.load(handle)
            if not isinstance(legacy, list) or any(not isinstance(row, dict) for row in legacy):
                raise ValueError("journal must contain a list of objects")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            # Keep corrupt or unsupported data in place for manual recovery. Never
            # interpret it as an empty journal and then overwrite it.
            raise ValueError(f"Legacy journal at {JOURNAL_PATH} is unreadable; preserved for recovery: {exc}") from exc
        if legacy:
            save_journal_to_db(legacy)
            return
    # No legacy JSON - seed from positions table
    _seed_journal_from_positions()


def save_journal_to_db(entries: list[dict[str, Any]]) -> None:
    """Atomically replace the authoritative journal snapshot in SQLite."""
    _get_db().init_schema()
    with _get_db().transaction(immediate=True) as conn:
        conn.execute("DELETE FROM paper_journal_entries")
        for ordinal, entry in enumerate(entries):
            entry_id = str(entry.get("id") or f"journal:{ordinal}")
            conn.execute(
                "INSERT INTO paper_journal_entries (id, ordinal, record_json) VALUES (?, ?, ?)",
                (entry_id, ordinal, json.dumps(entry, default=str, separators=(",", ":"))),
            )


def _write_cache(entries: list[dict[str, Any]]) -> None:
    with _JOURNAL_LOCK:
        JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = JOURNAL_PATH.with_suffix(JOURNAL_PATH.suffix + ".tmp")
        with tmp_path.open("w") as handle:
            json.dump(entries, handle, indent=2, default=str)
        os.replace(tmp_path, JOURNAL_PATH)


def load_journal() -> list[dict[str, Any]]:
    with _JOURNAL_LOCK:
        _migrate_legacy_cache_if_needed()
        entries = load_journal_from_db()
        _write_cache(entries)
        return entries


def save_journal(entries: list[dict[str, Any]]) -> None:
    save_journal_to_db(entries)
    _write_cache(entries)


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
