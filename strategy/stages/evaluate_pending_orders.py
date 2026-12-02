"""Stage 4 — Evaluate pending orders vs session opening prices.

Pending orders scheduled for the next session are evaluated against the
current session's opening prices.  If a price gap at the open would
trigger a stop or already satisfy a target, the order is flagged for
cancellation so it does not execute at a stale price.
"""

from datetime import date
from typing import Any

from data.db import OrderRepository, get_db
from data.loader import get_loader


def evaluate_pending_orders(
    session_date: date,
    *,
    cfg: dict | None = None,
) -> dict[str, Any]:
    """Evaluate pending orders against session opening prices.

    Parameters
    ----------
    session_date:
        The session whose opening prices are used for evaluation.
    cfg:
        Optional configuration dict (unused directly but kept for API
        consistency).

    Returns
    -------
    dict
        ``{
            "session_date": session_date,
            "evaluated": int,                       # number of pending orders evaluated
            "pending_orders": list[dict],           # per-order evaluation details
        }``
    """
    order_repo = OrderRepository(get_db())
    loader = get_loader()

    pending = order_repo.list(status="pending") or []
    pending_orders: list[dict[str, Any]] = []

    for o in pending:
        symbol = o["symbol"]
        direction = o["direction"]
        stop = float(o["stop"])
        target = float(o["target"])
        entry = float(o["entry"])
        action = "keep"
        reason = ""

        try:
            df = loader.load_ohlcv(symbol, session_date, session_date)
            if df is not None and not df.empty:
                bar = df.iloc[-1]
                open_price = float(bar["open"])

                if direction == "LONG":
                    if open_price <= stop:
                        action = "cancel"
                        reason = (
                            f"gap below stop {stop:.2f} at open {open_price:.2f}"
                        )
                    elif open_price >= target:
                        action = "cancel"
                        reason = (
                            f"target {target:.2f} already reached at open "
                            f"{open_price:.2f}"
                        )
                elif direction == "SHORT":
                    if open_price >= stop:
                        action = "cancel"
                        reason = (
                            f"gap above stop {stop:.2f} at open {open_price:.2f}"
                        )
                    elif open_price <= target:
                        action = "cancel"
                        reason = (
                            f"target {target:.2f} already reached at open "
                            f"{open_price:.2f}"
                        )
        except Exception as exc:  # noqa: BLE001
            # Data unavailable — keep order pending rather than acting
            # on a stale price.
            reason = f"data unavailable: {exc}"

        pending_orders.append(
            {
                "order_id": o["id"],
                "symbol": symbol,
                "direction": direction,
                "entry": entry,
                "stop": stop,
                "target": target,
                "scan_date": o["scan_date"].isoformat() if hasattr(o["scan_date"], "isoformat") else str(o["scan_date"]),
                "action": action,
                "reason": reason,
            }
        )

    return {
        "session_date": session_date,
        "evaluated": len(pending_orders),
        "pending_orders": pending_orders,
    }
