"""Stage 5 — Refresh existing positions.

Refreshes open paper positions (from the local trade journal) as of the
current session date, using the EOD bar data for stop / target / max
holding evaluation.  Refreshed entries (marks, unrealized P&L) are
persisted back to the journal.
"""

from datetime import date
from typing import Any

from data.loader import get_loader
from paper.journal import load_journal
from paper.positions import refresh_paper_entries


def refresh_positions(
    session_date: date,
    *,
    loader=None,
) -> dict[str, Any]:
    """Refresh open paper positions as of *session_date*.

    Returns
    -------
    dict
        ``{
            "as_of": session_date,
            "refreshed": list of refreshed entries,
            "refreshed_count": number of positions processed,
        }``
    """
    loader = loader or get_loader()
    entries = load_journal()
    updated = refresh_paper_entries(entries, as_of=session_date, loader=loader)
    open_entries = [
        e
        for e in entries
        if e.get("type") == "paper" and e.get("status") == "open"
    ]
    refreshed = [
        e for e in updated if e.get("type") == "paper" and e.get("status") == "open"
    ]
    return {
        "as_of": session_date,
        "refreshed_count": len(refreshed) if refreshed is not None else 0,
        "open_entries": open_entries,
        "refreshed": refreshed,
    }
