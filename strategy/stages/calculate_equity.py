"""Stage 12 — Calculate portfolio equity.

Computes current portfolio equity using the shared live mark-to-market
valuation and persists one ``daily_equity`` point per portfolio/session.

The persisted ``daily_equity.equity_date`` is the requested session date. Live
price marks may resolve to the latest cached close at or before that date, so a
mark can be older than the session date. Portfolios with incomplete/stale or
invalid marks, or with a position-query error, never persist ``daily_equity``.
Incomplete portfolios have ``total_equity`` (and any unavailable position-
derived fields) set to ``None`` rather than stale snapshot equity; a
position-query error is reported with ``valuation_status:
position_query_error`` and null position-derived metrics instead of zero
positions. Overall ``total_equity`` is ``None`` whenever any portfolio is
incomplete, and all overall aggregate fields are ``None`` with
``valuation_status: position_query_error`` when any portfolio has a
position-query error.
"""

import sqlite3
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from config import load_strategy
from data.db import (
    DailyEquityRepository,
    PortfolioRepository,
    PositionRepository,
    get_db,
)
from data.portfolio import PortfolioAccount
from data.valuation import calculate_live_mark_to_market


def _money(value: Any) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calculate_portfolio_equity(
    session_date: date,
    *,
    cfg: dict | None = None,
    loader: Any = None,
) -> dict[str, Any]:
    """Calculate portfolio equity as of *session_date* and persist it.

    Persisted ``daily_equity.equity_date`` is *session_date*. Price marks are
    resolved from the latest cached close at or before *session_date* and may
    therefore be from an earlier day. Incomplete or position-query-error
    portfolios are skipped (no daily_equity write); see the module docstring
    for their explicit status fields and overall aggregate null behavior.

    Parameters
    ----------
    session_date:
        The trading session date recorded as ``equity_date``.
    cfg:
        Optional configuration dict.
    loader:
        Optional market data loader (defaults to the configured loader).

    Returns
    -------
    dict
        ``{
            "portfolios": {id: {"cash": float, "total_equity": float, ...}},
            "overall": {...},
            "daily_equity": [...],
            "skipped_daily_equity": [...],
        }``
    """
    cfg = cfg or load_strategy()
    db = get_db()
    db.init_schema()
    port_repo = PortfolioRepository(db)
    pos_repo = PositionRepository(db)
    equity_repo = DailyEquityRepository(db)

    portfolios = port_repo.list()
    if not portfolios:
        return {"error": "no portfolios found"}

    result: dict[str, Any] = {}
    persisted: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for p in portfolios:
        pid = p["id"]
        portfolio = dict(p)
        name = portfolio.get("name") or ""
        try:
            positions = [dict(row) for row in pos_repo.list(portfolio_id=pid)]
        except (sqlite3.Error, FileNotFoundError, RuntimeError) as exc:
            reason = f"positions query failed for portfolio {pid}: {exc}"
            result[pid] = {
                "name": name,
                "cash": None,
                "long_market_value": None,
                "short_market_value": None,
                "total_equity": None,
                "realized_pnl": None,
                "unrealized_pnl": None,
                "transaction_costs": None,
                "gross_exposure": None,
                "net_exposure": None,
                "valuation_complete": False,
                "valuation_status": "position_query_error",
                "valuation_error": reason,
                "missing_prices": [reason],
                "equity_persisted": False,
            }
            skipped.append({
                "portfolio_id": pid,
                "equity_date": session_date.isoformat(),
                "status": "skipped_position_query_error",
                "reason": reason + "; daily_equity not persisted",
                "missing_prices": [reason],
            })
            continue

        mtm = calculate_live_mark_to_market(
            portfolio,
            positions,
            as_of=session_date,
            loader=loader,
            strategy=cfg,
        )

        account = PortfolioAccount(pid, read_only=True, db=db)
        account.calculate_total_equity(persist=False)
        summary = account.get_summary()

        complete = bool(mtm.get("complete"))
        missing_prices = list(mtm.get("missing_prices") or [])
        if complete and mtm.get("current_capital") is not None:
            total_equity: float | None = _money(mtm["current_capital"])
        else:
            # Never persist stale snapshot-ledger equity as daily history.
            total_equity = None

        long_mv = _money(summary.get("long_market_value", 0))
        short_mv = _money(summary.get("short_market_value", 0))
        gross = _money(abs(long_mv) + abs(short_mv))
        net = _money(long_mv - short_mv)

        result[pid] = {
            "name": name,
            "cash": _money(summary.get("cash", 0)),
            "long_market_value": long_mv,
            "short_market_value": short_mv,
            "total_equity": total_equity,
            "realized_pnl": _money(mtm.get("realized_pnl", 0)),
            "unrealized_pnl": _money(mtm.get("unrealized_pnl", 0)),
            "transaction_costs": _money(summary.get("transaction_costs", 0)),
            "gross_exposure": gross,
            "net_exposure": net,
            "valuation_complete": complete,
            "valuation_status": "complete" if complete else "incomplete",
            "valuation_error": "; ".join(missing_prices) if missing_prices else None,
            "missing_prices": missing_prices,
            "equity_persisted": complete,
        }

        if complete and total_equity is not None:
            # One idempotent point per portfolio/session (upsert by repo).
            equity_repo.record(pid, session_date, Decimal(str(total_equity)))
            persisted.append({"portfolio_id": pid, "equity_date": session_date.isoformat(), "equity": total_equity})
        else:
            reason = (
                "incomplete live valuation (missing/stale marks: "
                + "; ".join(missing_prices)
                + "); daily_equity not persisted"
            ) if missing_prices else "incomplete live valuation; daily_equity not persisted"
            skipped.append({
                "portfolio_id": pid,
                "equity_date": session_date.isoformat(),
                "status": "skipped_incomplete",
                "reason": reason,
                "missing_prices": missing_prices,
            })

    position_errors = [
        v for v in result.values() if v.get("valuation_status") == "position_query_error"
    ]
    if position_errors:
        overall = {
            "total_cash": None,
            "long_market_value": None,
            "short_market_value": None,
            "total_equity": None,
            "realized_pnl": None,
            "unrealized_pnl": None,
            "transaction_costs": None,
            "gross_exposure": None,
            "net_exposure": None,
            "valuation_complete": False,
            "valuation_status": "position_query_error",
        }
    else:
        total_cash = sum(v["cash"] for v in result.values())
        total_long = sum(v["long_market_value"] for v in result.values())
        total_short = sum(v["short_market_value"] for v in result.values())
        total_gross = sum(v["gross_exposure"] for v in result.values())
        total_realized = sum(v["realized_pnl"] for v in result.values())
        total_unrealized = sum(v["unrealized_pnl"] for v in result.values())
        total_txn_cost = sum(v["transaction_costs"] for v in result.values())
        all_complete = all(v["valuation_complete"] for v in result.values())
        total_equity = sum(v["total_equity"] for v in result.values() if v["total_equity"] is not None)

        overall = {
            "total_cash": _money(total_cash),
            "long_market_value": _money(total_long),
            "short_market_value": _money(total_short),
            "total_equity": _money(total_equity) if all_complete else None,
            "realized_pnl": _money(total_realized),
            "unrealized_pnl": _money(total_unrealized),
            "transaction_costs": _money(total_txn_cost),
            "gross_exposure": _money(total_gross),
            "net_exposure": _money(total_long - total_short),
            "valuation_complete": all_complete,
        }

    return {
        "portfolios": result,
        "overall": overall,
        "daily_equity": persisted,
        "skipped_daily_equity": skipped,
    }
