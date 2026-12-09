"""Stage 4 — Evaluate pending orders vs session opening prices.

Pending orders scheduled for the next session are evaluated against the
current session's opening prices.  If a price gap at the open would
trigger a stop or already satisfy a target, the order is cancelled so it
does not execute at a stale price.  Orders that are due and still valid
are filled at the session open, producing an execution and an open
position.
"""

from datetime import date
from typing import Any

from data.db import (
    ExecutionRepository,
    OrderRepository,
    PositionRepository,
    TransactionRepository,
    get_db,
)
from data.loader import get_loader


def _as_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _max_holding_days(cfg: dict) -> int:
    holding = cfg.get("timeframe", {}).get("holding_period_days", [3, 10])
    if isinstance(holding, (list, tuple)) and len(holding) >= 2:
        return int(holding[1])
    return 10


def evaluate_pending_orders(
    session_date: date,
    *,
    cfg: dict | None = None,
    loader=None,
    portfolio_id: str | None = None,
) -> dict[str, Any]:
    """Evaluate (and fill) pending orders against the session open.

    Orders whose ``scan_date`` is on or before *session_date* are due.
    A due order is cancelled if the open has already gapped through its
    stop or target; otherwise it is filled at the open (with configured
    slippage) and an open position is recorded.

    Parameters
    ----------
    session_date:
        The session whose opening prices are used for evaluation.
    cfg:
        Optional configuration dict.
    loader:
        Optional market-data loader.  Defaults to the cached loader.
    portfolio_id:
        Optional portfolio filter.  ``None`` evaluates all portfolios.

    Returns
    -------
    dict
        ``{
            "session_date": session_date,
            "evaluated": int,
            "pending_orders": list[dict],   # per-order evaluation details
            "filled": list[dict],           # orders filled this session
            "transactions": list[dict],     # ENTRY transactions recorded
            "cancelled": int,
        }``
    """
    cfg = cfg or {}
    db = get_db()
    order_repo = OrderRepository(db)
    execution_repo = ExecutionRepository(db)
    position_repo = PositionRepository(db)
    transaction_repo = TransactionRepository(db)
    loader = loader or get_loader()

    slip_bps = float(cfg.get("execution", {}).get("slippage_bps", 0) or 0)
    max_holding_days = _max_holding_days(cfg)

    pending = order_repo.list(portfolio_id=portfolio_id, status="pending") or []
    details: list[dict[str, Any]] = []
    filled: list[dict[str, Any]] = []
    transactions: list[dict[str, Any]] = []
    cancelled = 0

    for order in pending:
        order_id = order["id"]
        symbol = order["symbol"]
        direction = order["direction"]
        stop = float(order["stop"])
        target = float(order["target"])
        entry = float(order["entry"])
        shares = int(order["shares"])

        action = "keep"
        reason = ""
        open_price: float | None = None

        try:
            df = loader.load_ohlcv(symbol, session_date, session_date)
            if df is not None and not df.empty:
                open_price = float(df.iloc[-1]["open"])
        except Exception as exc:  # noqa: BLE001
            reason = f"data unavailable: {exc}"

        if open_price is not None:
            if direction == "LONG":
                if open_price <= stop:
                    action = "cancel"
                    reason = f"gap below stop {stop:.2f} at open {open_price:.2f}"
                elif open_price >= target:
                    action = "cancel"
                    reason = f"target {target:.2f} already reached at open {open_price:.2f}"
            elif direction == "SHORT":
                if open_price >= stop:
                    action = "cancel"
                    reason = f"gap above stop {stop:.2f} at open {open_price:.2f}"
                elif open_price <= target:
                    action = "cancel"
                    reason = f"target {target:.2f} already reached at open {open_price:.2f}"

        record: dict[str, Any] = {
            "order_id": order_id,
            "symbol": symbol,
            "direction": direction,
            "entry": entry,
            "stop": stop,
            "target": target,
            "scan_date": _as_date(order["scan_date"]).isoformat(),
            "action": action,
            "reason": reason,
        }

        if action == "cancel":
            order_repo.update_status(order_id, "cancelled")
            cancelled += 1
            details.append(record)
            continue

        # Only orders due on/before this session may fill.
        if _as_date(order["scan_date"]) > session_date:
            details.append(record)
            continue

        if open_price is None:
            details.append(record)
            continue

        if execution_repo.list_by_order(order_id):
            details.append(record)
            continue

        if direction == "LONG":
            fill_price = open_price * (1 + slip_bps / 10_000.0)
        else:
            fill_price = open_price * (1 - slip_bps / 10_000.0)

        execution_repo.record(
            execution_id=f"exec:{order_id}",
            order_id=order_id,
            price=fill_price,
            quantity=shares,
            execution_date=session_date,
            cost=0,
        )
        position_repo.open(
            position_id=f"pos:{order_id}",
            portfolio_id=order["portfolio_id"],
            order_id=order_id,
            symbol=symbol,
            direction=direction,
            entry_date=session_date,
            entry_price=fill_price,
            stop=stop,
            target=target,
            shares=shares,
            max_holding_days=max_holding_days,
        )
        order_repo.update_status(order_id, "filled", fill_price, session_date)
        transaction_repo.record(
            transaction_id=f"txn:entry:{order_id}",
            portfolio_id=order["portfolio_id"],
            transaction_date=session_date,
            transaction_type="ENTRY",
            amount=fill_price * shares,
            symbol=symbol,
            quantity=shares,
            order_id=order_id,
            position_id=f"pos:{order_id}",
        )
        transactions.append(
            {
                "transaction_id": f"txn:entry:{order_id}",
                "type": "ENTRY",
                "symbol": symbol,
                "quantity": shares,
                "amount": round(fill_price * shares, 2),
                "date": session_date.isoformat(),
            }
        )

        filled.append(
            {
                "order_id": order_id,
                "symbol": symbol,
                "direction": direction,
                "shares": shares,
                "fill_price": round(fill_price, 2),
                "stop": stop,
                "target": target,
                "fill_date": session_date.isoformat(),
            }
        )
        record["action"] = "fill"
        record["fill_price"] = round(fill_price, 2)
        details.append(record)

    return {
        "session_date": session_date,
        "evaluated": len(details),
        "pending_orders": details,
        "filled": filled,
        "transactions": transactions,
        "cancelled": cancelled,
    }
