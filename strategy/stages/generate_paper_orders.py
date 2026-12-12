"""Stage 10 — Generate paper orders for the next session.

Takes the risk‑filtered candidates and generates paper orders targeting
the *next* session open.  Orders are persisted in the database with a
pending status so that they only execute at the next session open (never
at today's close/open prices).
"""

from datetime import date, timedelta
from typing import Any

from config import load_strategy
from data.db import OrderRepository, get_db


def _next_session_open(session_date: date) -> date:
    """Return the date of the next trading session open after session_date."""
    candidate = session_date + timedelta(days=1)
    # Skip weekends (naive approximation of NSE holidays).
    while candidate.weekday() >= 5:
        candidate = candidate + timedelta(days=1)
    return candidate


def generate_paper_orders(
    candidates: list[dict[str, Any]],
    session_date: date,
    *,
    cfg: dict | None = None,
    portfolio_id: str = "paper_trading",
) -> dict[str, Any]:
    """Generate pending paper orders for the next session.

    Parameters
    ----------
    candidates:
        Risk‑filtered candidate list from ``apply_risk_constraints``.
    session_date:
        The session during which the orders were generated; the next
        session open date is derived from it.
    cfg:
        Optional strategy configuration dict.
    portfolio_id:
        Target portfolio for the orders.

    Returns
    -------
    dict
        ``{
            "session_date": session_date,
            "next_session_open": date,
            "orders": list[dict],
            "generated_count": int,
        }``
    """
    cfg = cfg or load_strategy()
    strategy_version = str(cfg.get("version", "1.0.0"))
    risk = cfg.get("risk", {})
    risk_limits = {
        "max_risk_per_trade_pct": float(risk.get("max_risk_per_trade_pct", 0.5)),
        "max_position_pct": float(risk.get("max_position_pct", 10.0)),
        "max_open_positions": float(risk.get("max_open_positions", 5)),
        "max_gross_exposure_pct": float(risk.get("max_gross_exposure_pct", 100.0)),
        "max_short_exposure_pct": float(risk.get("max_short_exposure_pct", 50.0)),
    }

    next_open = _next_session_open(session_date)
    order_repo = OrderRepository(get_db())

    orders: list[dict[str, Any]] = []
    generated: list[dict[str, Any]] = []

    for cand in candidates:
        symbol = cand.get("symbol", "")
        direction = cand.get("direction", "LONG")
        entry = float(cand.get("entry", 0.0))
        stop = float(cand.get("stop", entry))
        target = float(cand.get("target", entry))
        shares = int(cand.get("shares", 1) or 1)
        rr = float(cand.get("rr", 0.0))
        pattern = cand.get("pattern") or ""

        order_id = f"paper-{symbol}-{direction}-{next_open.isoformat()}"

        # Idempotency: skip if an order already exists for this target.
        existing = order_repo.get(order_id)
        if existing is not None:
            orders.append({"order_id": order_id, "symbol": symbol, "direction": direction, "status": "existing", "skipped": True})
            continue

        order_repo.create(
            order_id=order_id,
            portfolio_id=portfolio_id,
            symbol=symbol,
            direction=direction,
            entry=entry,
            stop=stop,
            target=target,
            shares=shares,
            rr=rr,
            pattern=pattern,
            scan_date=next_open,
            strategy_version=strategy_version,
            risk_limits=risk_limits,
        )
        rejection = order_repo.rejection(order_id)
        if rejection:
            orders.append({"order_id": order_id, "symbol": symbol, "direction": direction,
                           "status": "rejected", "reason": rejection["reason"]})
            continue
        orders.append(
            {
                "order_id": order_id,
                "symbol": symbol,
                "direction": direction,
                "entry": entry,
                "stop": stop,
                "target": target,
                "shares": shares,
                "rr": rr,
                "scan_date": next_open.isoformat(),
                "status": "pending",
            }
        )

    return {
        "session_date": session_date,
        "next_session_open": next_open,
        "orders": orders,
        "generated_count": len(orders),
    }
