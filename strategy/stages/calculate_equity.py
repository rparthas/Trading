"""Stage 12 — Calculate portfolio equity.

Computes the total equity for a given session date by combining:
- cash from the latest portfolio snapshot,
- unrealized P&L of open positions (paper and/or db),
- transaction costs already recorded.

Returns a dict with per-portfolio equity and overall totals.
"""

from datetime import date
from typing import Any

from data.db import get_db, PortfolioRepository, PositionRepository, PortfolioSnapshotRepository
from config import load_strategy


def calculate_portfolio_equity(
    session_date: date,
    *,
    cfg: dict | None = None,
) -> dict[str, Any]:
    """Calculate portfolio equity as of *session_date*.

    Parameters
    ----------
    session_date:
        The trading session date.
    cfg:
        Optional configuration dict (unused directly but kept for API).

    Returns
    -------
    dict
        ``{
            "portfolios": {id: {"cash": float, "total_equity": float, ...}},
            "overall": {
                "total_cash": float,
                "long_market_value": float,
                "short_market_value": float,
                "total_equity": float,
                "realized_pnl": float,
                "unrealized_pnl": float,
                "transaction_costs": float,
                "gross_exposure": float,
                "net_exposure": float,
            },
        }``
    """
    cfg = cfg or load_strategy()
    port_repo = PortfolioRepository(get_db())
    snap_repo = PortfolioSnapshotRepository(get_db())
    pos_repo = PositionRepository(get_db())

    # Resolve primary portfolio id ("primary-paper" or first found)
    portfolios = port_repo.list()
    if not portfolios:
        return {"error": "no portfolios found"}
    selected_id = portfolios[0]["id"]  # assume first is primary

    # Latest snapshot for this portfolio
    try:
        snaps = snap_repo.list(portfolio_id=selected_id)
        latest_snap = dict(snaps[-1]) if snaps else {}
    except Exception:
        latest_snap = {}

    result = {}

    for p in portfolios:
        pid = p["id"]
        name = p["name"] or ""
        snapshot = latest_snap if latest_snap else {}
        cash = float(snapshot.get("cash", 0) or 0)
        long_mv = float(snapshot.get("long_market_value", 0) or 0)
        short_mv = float(snapshot.get("short_market_value", 0) or 0)
        realized = float(snapshot.get("realized_pnl", 0) or 0)
        unrealized = float(snapshot.get("unrealized_pnl", 0) or 0)
        txn_cost = float(snapshot.get("transaction_costs", 0) or 0)
        gross = long_mv + short_mv
        net = long_mv - short_mv
        total_equity = cash + gross

        result[pid] = {
            "name": name,
            "cash": cash,
            "long_market_value": long_mv,
            "short_market_value": short_mv,
            "total_equity": total_equity,
            "realized_pnl": realized,
            "unrealized_pnl": unrealized,
            "transaction_costs": txn_cost,
            "gross_exposure": gross,
            "net_exposure": net,
        }

    # Overall totals across all portfolios
    total_cash = sum(v.get("cash", 0) for v in result.values() if isinstance(v.get("cash"), (int, float)))
    total_long = sum(v.get("long_market_value", 0) for v in result.values() if isinstance(v.get("long_market_value"), (int, float)))
    total_short = sum(v.get("short_market_value", 0) for v in result.values() if isinstance(v.get("short_market_value"), (int, float)))
    total_gross = total_long + total_short
    total_realized = sum(v.get("realized_pnl", 0) for v in result.values() if isinstance(v.get("realized_pnl"), (int, float)))
    total_unrealized = sum(v.get("unrealized_pnl", 0) for v in result.values() if isinstance(v.get("unrealized_pnl"), (int, float)))
    total_txn_cost = sum(v.get("transaction_costs", 0) for v in result.values() if isinstance(v.get("transaction_costs"), (int, float)))

    overall = {
        "total_cash": total_cash,
        "long_market_value": total_long,
        "short_market_value": total_short,
        "total_equity": total_cash + total_gross,
        "realized_pnl": total_realized,
        "unrealized_pnl": total_unrealized,
        "transaction_costs": total_txn_cost,
        "gross_exposure": total_gross,
        "net_exposure": total_long - total_short,
    }

    return {
        "portfolios": result,
        "overall": overall,
    }
