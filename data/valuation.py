"""Shared live mark-to-market valuation for paper portfolios.

This is the single source of truth for current position marks, realized and
unrealized P&L, valuation completeness, and current capital. Both the paper
portfolio CLI and portfolio performance reporting use this implementation.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any, Sequence


def calculate_live_mark_to_market(
    portfolio: dict[str, Any],
    positions: Sequence[dict[str, Any]],
    *,
    as_of: date | None = None,
    loader: Any = None,
    strategy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Mark open positions to the latest available cached close.

    Semantics preserved from the paper portfolio command:
    - realized P&L comes from closed positions' recorded ``realized_pnl``;
    - open positions are marked using the latest cached close, reversed for
      SHORT positions;
    - a missing/invalid/stale mark makes the valuation incomplete and
      ``current_capital`` is None rather than a partial fabricated value;
    - ``current_capital`` is initial capital + realized + unrealized.
    """
    from config import load_strategy
    from data.loader import get_loader

    today = as_of or date.today()
    loader = loader if loader is not None else get_loader()
    strategy = strategy if strategy is not None else load_strategy()
    max_stale_days = int(strategy.get("data", {}).get("max_stale_days", 5))
    open_positions = [p for p in positions if not p.get("exit_date")]
    realized_pnl = sum(float(p.get("realized_pnl") or 0) for p in positions if p.get("exit_date"))
    unrealized_pnl = 0.0
    marks: list[dict] = []
    missing: list[str] = []

    for position in open_positions:
        symbol = str(position.get("symbol") or "")
        try:
            frame = loader.load_ohlcv(symbol, today - timedelta(days=30), today)
            if frame is None or frame.empty:
                raise ValueError("no cached market data")
            frame = frame.sort_index()
            mark_date = frame.index[-1].date()
            mark_price = float(frame.iloc[-1]["close"])
            if not math.isfinite(mark_price) or mark_price <= 0:
                raise ValueError("invalid latest close")
            age_days = (today - mark_date).days
            if age_days > max_stale_days:
                raise ValueError(f"latest close {mark_date} is stale")
        except Exception as exc:  # noqa: BLE001
            missing.append(f"{symbol}: {exc}")
            continue

        entry = float(position["entry_price"])
        shares = int(position["shares"])
        direction = str(position.get("direction", "LONG")).upper()
        pnl = (mark_price - entry) * shares
        if direction == "SHORT":
            pnl = -pnl
        unrealized_pnl += pnl
        marks.append({
            "order_id": position.get("order_id"),
            "symbol": symbol,
            "direction": direction,
            "shares": shares,
            "entry_date": position.get("entry_date"),
            "entry_price": entry,
            "mark_price": mark_price,
            "as_of": mark_date.isoformat(),
            "market_value": mark_price * shares,
            "unrealized_pnl": round(pnl, 2),
        })

    initial_capital = float(portfolio.get("initial_capital") or 0)
    complete = not missing
    valuation_as_of = min((m["as_of"] for m in marks), default=None)
    return {
        "current_capital": round(initial_capital + realized_pnl + unrealized_pnl, 2) if complete else None,
        "initial_capital": initial_capital,
        "realized_pnl": round(realized_pnl, 2),
        "unrealized_pnl": round(unrealized_pnl, 2),
        "complete": complete,
        "as_of": valuation_as_of,
        "marks": marks,
        "missing_prices": missing,
    }
