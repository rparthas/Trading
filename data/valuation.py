"""Shared live mark-to-market valuation for paper portfolios.

This is the single source of truth for current position marks, realized and
unrealized P&L, valuation completeness, and current capital. Both the paper
portfolio CLI and portfolio performance reporting use this implementation.

Mark prices use the latest available close on or before the requested date
(usually the latest cached close, subject to the loader's normal cache
behaviour). Position validation and per-position rounding are handled here so
that displayed row values add up to the reported totals.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Sequence


_MONEY = Decimal("0.01")


def _money(value: Decimal) -> float:
    """Quantize a Decimal monetary value with ROUND_HALF_UP."""
    return float(value.quantize(_MONEY, rounding=ROUND_HALF_UP))


def _parse_positive_decimal(raw: Any, label: str) -> Decimal:
    """Parse a positive finite decimal, raising ValueError with a clear reason."""
    if raw is None or isinstance(raw, bool):
        raise ValueError(f"missing {label}")
    text = str(raw).strip()
    if not text:
        raise ValueError(f"missing {label}")
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid {label} {raw!r}") from exc
    if not value.is_finite():
        raise ValueError(f"invalid {label} {raw!r}")
    return value


def _parse_entry_price(raw: Any) -> Decimal:
    value = _parse_positive_decimal(raw, "entry price")
    if value <= 0:
        raise ValueError(f"invalid entry price {raw!r}")
    return value


def _parse_shares(raw: Any) -> int:
    value = _parse_positive_decimal(raw, "share quantity")
    if value <= 0:
        raise ValueError(f"invalid share quantity {raw!r}")
    if value != value.to_integral_value():
        raise ValueError(f"invalid share quantity {raw!r}")
    return int(value)


def _parse_realized_pnl(raw: Any) -> Decimal:
    """Parse a closed-position realized P&L; blank values mean zero."""
    if raw is None:
        return Decimal("0.00")
    if isinstance(raw, bool):
        raise ValueError(f"invalid realized_pnl {raw!r}")
    text = str(raw).strip()
    if not text:
        return Decimal("0.00")
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid realized_pnl {raw!r}") from exc
    if not value.is_finite():
        raise ValueError(f"invalid realized_pnl {raw!r}")
    return value.quantize(_MONEY, rounding=ROUND_HALF_UP)


def calculate_live_mark_to_market(
    portfolio: dict[str, Any],
    positions: Sequence[dict[str, Any]],
    *,
    as_of: date | None = None,
    loader: Any = None,
    strategy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Mark open positions to the latest available close on/before ``as_of``.

    Semantics preserved from the paper portfolio command:
    - realized P&L comes from closed positions' recorded ``realized_pnl``;
    - open positions are marked using the latest close available at or before
      the requested date, reversed for SHORT positions;
    - a missing/invalid/stale mark or malformed entry price/share quantity
      makes the valuation incomplete and ``current_capital`` is None rather
      than a partial fabricated value;
    - per-position monetary values are rounded to cents before summing, so
      displayed position rows add up to the reported realized/unrealized P&L;
    - ``current_capital`` is initial capital + realized + unrealized using the
      same rounded components.
    """
    from config import load_strategy
    from data.loader import get_loader

    today = as_of or date.today()
    loader = loader if loader is not None else get_loader()
    strategy = strategy if strategy is not None else load_strategy()
    max_stale_days = int(strategy.get("data", {}).get("max_stale_days", 5))
    open_positions = [p for p in positions if not p.get("exit_date")]
    realized_pnl = Decimal("0.00")
    unrealized_pnl = Decimal("0.00")
    marks: list[dict] = []
    missing: list[str] = []

    for position in positions:
        if not position.get("exit_date"):
            continue
        symbol = str(position.get("symbol") or position.get("order_id") or "")
        try:
            realized_pnl += _parse_realized_pnl(position.get("realized_pnl"))
        except ValueError as exc:
            missing.append(f"{symbol}: {exc}")

    for position in open_positions:
        symbol = str(position.get("symbol") or position.get("order_id") or "")
        direction = str(position.get("direction", "LONG")).upper()

        position_issues: list[str] = []
        entry_dec: Decimal | None = None
        shares: int | None = None
        try:
            entry_dec = _parse_entry_price(position.get("entry_price"))
        except ValueError as exc:
            position_issues.append(f"{symbol}: {exc}")
        try:
            shares = _parse_shares(position.get("shares"))
        except ValueError as exc:
            position_issues.append(f"{symbol}: {exc}")
        if position_issues:
            missing.extend(position_issues)
            continue

        assert entry_dec is not None and shares is not None
        try:
            frame = loader.load_ohlcv(symbol, today - timedelta(days=30), today)
            if frame is None or frame.empty:
                raise ValueError("no cached market data")
            frame = frame.sort_index()
            mark_date = frame.index[-1].date()
            if mark_date > today:
                # Defensive: never use a close after the requested session date.
                eligible = frame[frame.index.date <= today]
                if eligible.empty:
                    raise ValueError(f"no close at or before {today.isoformat()}")
                mark_date = eligible.index[-1].date()
                mark_price = float(eligible.iloc[-1]["close"])
            else:
                mark_price = float(frame.iloc[-1]["close"])
            if not math.isfinite(mark_price) or mark_price <= 0:
                raise ValueError("invalid latest close")
            age_days = (today - mark_date).days
            if age_days > max_stale_days:
                raise ValueError(f"latest close {mark_date} is stale")
        except Exception as exc:  # noqa: BLE001
            missing.append(f"{symbol}: {exc}")
            continue

        entry = float(entry_dec)
        pnl_raw = (mark_price - entry) * shares
        if direction == "SHORT":
            pnl_raw = -pnl_raw
        pnl_dec = Decimal(str(pnl_raw)).quantize(_MONEY, rounding=ROUND_HALF_UP)
        unrealized_pnl += pnl_dec
        market_value_dec = (Decimal(str(mark_price)) * shares).quantize(
            _MONEY, rounding=ROUND_HALF_UP
        )
        marks.append({
            "order_id": position.get("order_id"),
            "symbol": symbol,
            "direction": direction,
            "shares": shares,
            "entry_date": position.get("entry_date"),
            "entry_price": entry,
            "mark_price": mark_price,
            "as_of": mark_date.isoformat(),
            "market_value": float(market_value_dec),
            "unrealized_pnl": float(pnl_dec),
        })

    initial_capital_raw = portfolio.get("initial_capital")
    try:
        initial_capital_dec = Decimal(str(initial_capital_raw or 0)).quantize(
            _MONEY, rounding=ROUND_HALF_UP
        )
    except (InvalidOperation, ValueError):
        missing.append(f"invalid initial capital {initial_capital_raw!r}")
        initial_capital_dec = Decimal("0.00")
    initial_capital = float(initial_capital_dec)
    complete = not missing
    valuation_as_of = min((m["as_of"] for m in marks), default=None)
    return {
        "current_capital": _money(initial_capital_dec + realized_pnl + unrealized_pnl) if complete else None,
        "initial_capital": initial_capital,
        "realized_pnl": _money(realized_pnl),
        "unrealized_pnl": _money(unrealized_pnl),
        "complete": complete,
        "status": "complete" if complete else "incomplete",
        "valuation_status": "complete" if complete else "incomplete",
        "valuation_error": "; ".join(missing) if missing else None,
        "as_of": valuation_as_of,
        "marks": marks,
        "missing_prices": missing,
    }
