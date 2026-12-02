"""Stage 9 — Apply portfolio risk constraints to candidate trades.

The candidates produced by ``generate_candidates`` are filtered against
the risk configuration (max open positions, max gross exposure, per‑
position size limits) and the portfolio's current holdings.  Deterministic
ordering (by symbol then direction) guarantees that repeated runs yield
identical outputs.
"""

from datetime import date
from typing import Any

from config import load_strategy
from data.db import get_db, PortfolioRepository, PositionRepository


def apply_risk_constraints(
    candidates: list[dict[str, Any]],
    session_date: date,
    *,
    cfg: dict | None = None,
    portfolio_id: str = "paper_trading",
) -> dict[str, Any]:
    """Filter candidates by risk limits.

    Parameters
    ----------
    candidates:
        List of candidate dicts returned by ``generate_candidates``.
    session_date:
        Session date for which exposures are evaluated.
    cfg:
        Optional full configuration dict.  If omitted, the global config
        is loaded.
    portfolio_id:
        Portfolio whose open positions are considered when applying
        limits.  Defaults to ``paper_trading`` (the paper engine).

    Returns
    -------
    dict
        ``{
            "session_date": date.isoformat(),
            "candidates_after_risk": list[dict],   # candidates that passed
            "kept_count": int,
            "removed_count": int,
            "excluded": list[dict],                # reasons why dropped
        }``
    """
    cfg = cfg or load_strategy()
    risk_cfg = cfg.get("risk", {})

    max_open_positions = int(risk_cfg.get("max_open_positions", 5))
    max_position_pct = float(risk_cfg.get("max_position_pct", 10.0)) / 100.0
    max_gross_exposure_pct = float(risk_cfg.get("max_gross_exposure_pct", 100.0)) / 100.0

    db = get_db()
    pos_repo = PositionRepository(db)
    port_repo = PortfolioRepository(db)

    # Resolve initial capital from portfolio, fallback to strategy config.
    initial_capital = float(risk_cfg.get("account_size", 1_000_000))
    portfolio = port_repo.get(portfolio_id)
    if portfolio:
        initial_capital = float(portfolio["initial_capital"])

    open_positions = [dict(p) for p in pos_repo.list(portfolio_id=portfolio_id, status="open")]
    held_symbols = {p["symbol"] for p in open_positions}
    current_long_exposure = sum(
        float(p["entry_price"]) * int(p["shares"]) for p in open_positions if p["direction"] == "LONG"
    )
    current_short_exposure = sum(
        float(p["entry_price"]) * int(p["shares"]) for p in open_positions if p["direction"] == "SHORT"
    )
    current_gross = current_long_exposure + current_short_exposure

    kept: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    # Deterministic ordering: by symbol then direction.
    ordered = sorted(
        candidates,
        key=lambda c: (c.get("symbol", ""), c.get("direction", "")),
    )

    for cand in ordered:
        symbol = cand.get("symbol", "")
        direction = cand.get("direction", "LONG")
        shares = int(cand.get("shares", 1) or 1)
        entry = float(cand.get("entry", 0.0))

        reasons: list[str] = []

        # Max open positions (do not block symbols already held).
        if len(open_positions) >= max_open_positions and symbol not in held_symbols:
            reasons.append(f"open positions at limit ({max_open_positions})")

        # Duplicate symbol.
        if symbol in held_symbols:
            reasons.append("symbol already held")

        notional = abs(entry) * shares

        # Max position size as % of capital.
        if initial_capital > 0 and (notional / initial_capital) > max_position_pct:
            reasons.append(
                f"position {notional / initial_capital:.1%} exceeds limit "
                f"{max_position_pct:.1%}"
            )

        # Max gross exposure as % of capital.
        if initial_capital > 0 and (
            (current_gross + notional) / initial_capital
        ) > max_gross_exposure_pct:
            reasons.append(
                f"gross exposure would exceed {max_gross_exposure_pct:.1%}"
            )

        if reasons:
            excluded.append(
                {
                    "symbol": symbol,
                    "direction": direction,
                    "entry": entry,
                    "shares": shares,
                    "reasons": reasons,
                }
            )
        else:
            kept.append(cand)

    return {
        "session_date": session_date.isoformat(),
        "candidates_after_risk": kept,
        "kept_count": len(kept),
        "removed_count": len(excluded),
        "excluded": excluded,
    }