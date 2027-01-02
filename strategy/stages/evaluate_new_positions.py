"""Stage 6 — Evaluate newly opened positions with same-session exit policy.

Positions opened earlier in the same session are checked against the
session's EOD bar using the shared stop / target / max‑holding exit
rules.  Positions that hit stop, target, or their max‑holding deadline
within the same session are closed out so post‑close orders never fill
using today's prices.
"""

from datetime import date, datetime
from typing import Any

import pandas as pd

from data.loader import get_loader
from paper.journal import load_journal
from paper.positions import close_paper_entry, paper_open_entries
from strategy.exit_rules import calc_pnl, check_bar_exit


def _end_of_session(session_date: date) -> pd.Timestamp:
    """Return the timestamp marking the end of the session day."""
    return pd.Timestamp(session_date) + pd.Timedelta(days=1)


def evaluate_new_positions(
    session_date: date,
    *,
    loader=None,
) -> dict[str, Any]:
    """Evaluate positions opened on *session_date* for same-session exit.

    Parameters
    ----------
    session_date:
        The current session date.
    loader:
        Optional data loader.  Defaults to the project's cached loader.

    Returns
    -------
    dict
        ``{
            "as_of": session_date,
            "evaluated": int,                       # positions evaluated
            "exited": list[dict],                   # positions closed this session
            "kept": list[dict],                     # positions still open
        }``
    """
    loader = loader or get_loader()
    entries = load_journal()

    open_today = [
        e
        for e in paper_open_entries(entries)
        if _parse_trade_date(e.get("trade_date")) == session_date
    ]

    exited: list[dict[str, Any]] = []
    kept: list[dict[str, Any]] = []

    max_exit = _end_of_session(session_date)

    for entry in open_today:
        symbol = entry["symbol"]
        entry_date = _parse_trade_date(entry["trade_date"])
        try:
            df = loader.load_ohlcv(symbol, entry_date, session_date)
        except Exception:
            kept.append({**entry, "note": "data unavailable, position kept open"})
            continue

        if df is None or df.empty:
            kept.append({**entry, "note": "no bar data, position kept open"})
            continue

        # Evaluate only bars from the entry date up to end of session
        df_eval = df[(df.index >= pd.Timestamp(entry_date)) & (df.index <= pd.Timestamp(session_date))]
        if df_eval.empty:
            kept.append({**entry, "note": "no session bar, position kept open"})
            continue

        # Use the last bar of the session for same-session exit evaluation
        bar = df_eval.iloc[-1]
        bar_date = bar.name.date() if hasattr(bar.name, "date") else session_date

        direction = entry["direction"]
        stop = float(entry["stop"])
        target = float(entry["target"])
        shares = int(entry["shares"])
        entry_price = float(entry["entry"])

        exit_price, reason = check_bar_exit(direction, stop, target, max_exit, bar, bar_date)

        if exit_price is None:
            mark = float(bar["close"])
            marked = dict(entry)
            marked["mark_price"] = mark
            marked["unrealized_pnl"] = round(
                calc_pnl(direction, entry_price, mark, shares), 2
            )
            marked["marked_at"] = session_date.isoformat()
            kept.append(marked)
            continue

        pnl = calc_pnl(direction, entry_price, float(exit_price), shares)
        updated_entries = close_paper_entry(
            entries,
            entry["id"],
            exit_price=float(exit_price),
            reason=reason or "same_session_exit",
            exit_date=bar_date,
        )
        # Update entries so subsequent closes in the same run see
        # the earlier closures (prevents losing earlier exits).
        entries = updated_entries
        exited.append(
            {
                "symbol": symbol,
                "direction": direction,
                "entry": entry_price,
                "exit_price": float(exit_price),
                "shares": shares,
                "pnl": round(pnl, 2),
                "exit_reason": reason,
                "exit_date": bar_date.isoformat(),
                "entries_count": len(updated_entries),
            }
        )

    return {
        "as_of": session_date,
        "evaluated": len(open_today),
        "exited": exited,
        "kept": kept,
    }


def _parse_trade_date(value: Any) -> date:
    """Parse a stored trade date, accepting ISO date and datetime strings."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ValueError(f"Invalid trade_date value: {value!r}")
    try:
        return date.fromisoformat(value)
    except ValueError:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        except ValueError as exc:
            raise ValueError(f"Invalid trade_date value: {value!r}") from exc
