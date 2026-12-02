"""Portfolio performance reporting module.

Calculates comprehensive performance metrics from portfolio accounting data
and database snapshots. All calculations are Decimal-safe with ROUND_HALF_UP.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from data.db import get_db, DailyEquityRepository, PortfolioSnapshotRepository
from data.portfolio import PortfolioAccount


# ── Constants ───────────────────────────────────────────────────────────────

DAYS_PER_YEAR: int = 365
ROUND: Decimal = Decimal("0.01")  # 2 decimal places for monetary values


# ── Helpers ───────────────────────────────────────────────────────────────────

def _to_decimal(value: Decimal | float | str | int | None, places: int = 2) -> Decimal:
    if value is None:
        return Decimal("0.00")
    d = Decimal(str(value))
    if places:
        quantize_str = Decimal("0.1") ** places
        return d.quantize(quantize_str, rounding=ROUND_HALF_UP)
    return d.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _cagr(total_return: Decimal, years: Decimal) -> Decimal:
    """Compound Annual Growth Rate.

    CAGR = (ending / beginning)^(1/n) - 1
    """
    if total_return <= Decimal("0.00") or years <= 0:
        return Decimal("0.00")
    # total_return is (final / initial), so we need (final/initial)^(1/n) - 1
    # total_return here is the absolute P&L ratio, i.e. (final - initial) / initial
    # But we'll compute from equity values directly
    return (total_return ** (Decimal("1") / years) - Decimal("1") * total_return).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _max_drawdown(equity_curve: Sequence[Decimal]) -> dict[str, Decimal]:
    """Calculate maximum drawdown from an equity curve.

    Drawdown = (peak - trough) / peak at any point
    Max drawdown = maximum drawdown over the entire period
    """
    if not equity_curve:
        return {"max_drawdown": Decimal("0.00"), "peak_index": None, "trough_index": None}

    peak = equity_curve[0]
    max_dd = Decimal("0.00")
    peak_idx = 0
    trough_idx = 0

    for i, value in enumerate(equity_curve):
        if value > peak:
            peak = value
            peak_idx = i
        dd = (peak - value) / peak if peak != 0 else Decimal("0.00")
        if dd > max_dd:
            max_dd = dd
            trough_idx = i

    return {
        "max_drawdown": max_dd.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
        "peak_index": peak_idx,
        "trough_index": trough_idx,
    }


# ── PortfolioPerformanceCalculator ──────────────────────────────────────────

class PortfolioPerformanceCalculator:
    """Calculate performance metrics for a portfolio from snapshots/ledger data.

    Supports both current-period and historical reporting from database snapshots.
    All monetary values use Decimal with ROUND_HALF_UP rounding.
    """

    def __init__(self, portfolio_id: str = "primary-paper") -> None:
        self.portfolio_id = portfolio_id
        self.db = get_db()
        self.snapshot_repo = PortfolioSnapshotRepository(self.db)
        self.daily_equity_repo = DailyEquityRepository(self.db)

    # ── Core metric extraction from PortfolioAccount ────────────────────────

    def from_account(self, account: PortfolioAccount) -> dict[str, Decimal]:
        """Build performance dict from a PortfolioAccount instance.

        Returns all core metrics required by Issue 13 acceptance criteria.
        """
        # Ensure total_equity is calculated
        account.calculate_total_equity()
        summary = account.get_summary()
        snapshot_date = summary.get("snapshot_date", date.today())

        return {
            "portfolio_id": self.portfolio_id,
            "initial_capital": summary.get("initial_capital", Decimal("0.00")),
            "cash": summary.get("cash", Decimal("0.00")),
            "long_mv": summary.get("long_market_value", Decimal("0.00")),
            "short_liability": summary.get("short_market_value", Decimal("0.00")),  # short = liability
            "total_equity": summary.get("total_equity", Decimal("0.00")),
            "realized_pnl": summary.get("realized_pnl", Decimal("0.00")),
            "unrealized_pnl": summary.get("unrealized_pnl", Decimal("0.00")),
            "transaction_costs": summary.get("transaction_costs", Decimal("0.00")),
            "borrowing_costs": summary.get("borrowing_costs", Decimal("0.00")),
            "gross_exposure": summary.get("gross_exposure", Decimal("0.00")),
            "net_exposure": summary.get("net_exposure", Decimal("0.00")),
            "snapshot_date": snapshot_date,
        }

    # ── Historical equity curve from snapshots ──────────────────────────────

    def _get_historical_equity_curve(self, start_date: date | None = None, end_date: date | None = None) -> list[tuple[date, Decimal]]:
        """Retrieve historical equity values from daily_equity table.

        Returns list of (date, equity) tuples sorted by date.
        """
        daily_equity = self.daily_equity_repo.list(portfolio_id=self.portfolio_id)

        # Convert to list of (date, Decimal) tuples
        # daily_equity returns sqlite3.Row objects; convert to dict first
        points: list[tuple[date, Decimal]] = []
        for row in daily_equity:
            row_dict = dict(row)
            eq_date_str = row_dict.get("equity_date", "")
            eq_value_str = row_dict.get("equity", "0.00")
            try:
                eq_date = date.fromisoformat(eq_date_str) if isinstance(eq_date_str, str) else date.today()
                eq_value = _to_decimal(eq_value_str)
                points.append((eq_date, eq_value))
            except (ValueError, TypeError):
                continue

        # Sort by date
        points.sort(key=lambda p: p[0])

        # Filter by date range if specified
        if start_date:
            points = [p for p in points if p[0] >= start_date]
        if end_date:
            points = [p for p in points if p[0] <= end_date]

        return points

    # ── Performance metrics from historical equity ──────────────────────────

    def daily_returns(self, start_date: date | None = None, end_date: date | None = None) -> list[dict[str, Any]]:
        """Calculate daily returns from historical equity curve.

        Returns list of dicts with date, return, and cumulative_return.
        """
        curve = self._get_historical_equity_curve(start_date, end_date)

        if len(curve) < 2:
            return []

        results: list[dict[str, Any]] = []
        cumulative = curve[0][1]  # start with first equity as base

        for i in range(1, len(curve)):
            prev_date, prev_equity = curve[i - 1]
            curr_date, curr_equity = curve[i]

            # Daily return = (curr - prev) / prev
            if prev_equity == 0:
                daily_return = Decimal("0.00")
            else:
                daily_return = ((curr_equity - prev_equity) / prev_equity * Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

            cumulative = (cumulative * (Decimal("1") + daily_return / Decimal("100"))).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

            results.append({
                "date": curr_date.isoformat(),
                "daily_return_pct": daily_return,
                "cumulative_return_pct": cumulative,
                "equity": curr_equity,
            })

        return results

    def cumulative_returns(self, start_date: date | None = None, end_date: date | None = None) -> Decimal:
        """Calculate cumulative total return over the period.

        Cumulative return = (final_equity - initial_equity) / initial_equity
        """
        curve = self._get_historical_equity_curve(start_date, end_date)

        if not curve or len(curve) < 1:
            return Decimal("0.00")

        initial_equity = curve[0][1]
        final_equity = curve[-1][1]

        if initial_equity == 0:
            return Decimal("0.00")

        cumulative = ((final_equity - initial_equity) / initial_equity * Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        return cumulative

    def cagr(self, start_date: date | None = None, end_date: date | None = None) -> Decimal:
        """Compound Annual Growth Rate.

        CAGR = (ending / beginning)^(1/n) - 1 where n = years
        """
        curve = self._get_historical_equity_curve(start_date, end_date)

        if not curve or len(curve) < 2:
            return Decimal("0.00")

        initial_equity = curve[0][1]
        final_equity = curve[-1][1]

        if initial_equity == 0:
            return Decimal("0.00")

        # Calculate number of years
        date_span = curve[-1][0] - curve[0][0]
        if isinstance(date_span, timedelta):
            years = Decimal(str(date_span.days)) / Decimal(str(DAYS_PER_YEAR))
        else:
            # Same day or invalid
            years = Decimal("0.00")

        if years <= 0:
            # Can't compute CAGR for zero-length period; fall back to total return
            return self.cumulative_returns(start_date, end_date)

        cagr_val = (((final_equity / initial_equity) ** (Decimal("1") / years) - Decimal("1")) * Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        return cagr_val

    def max_drawdown(self, start_date: date | None = None, end_date: date | None = None) -> dict[str, Decimal]:
        """Calculate maximum drawdown from historical equity curve.

        Returns dict with max_drawdown (as Decimal ratio), peak and trough dates/indices.
        """
        curve = self._get_historical_equity_curve(start_date, end_date)

        if not curve or len(curve) < 2:
            return {"max_drawdown": Decimal("0.00"), "peak_index": None, "trough_index": None}

        equity_values = [eq for _, eq in curve]
        result = _max_drawdown(equity_values)
        # Also return the peak and trough dates
        peak_idx = result["peak_index"]
        trough_idx = result["trough_index"]
        return {
            "max_drawdown": result["max_drawdown"],
            "peak_date": curve[peak_idx][0].isoformat() if peak_idx is not None else None,
            "trough_date": curve[trough_idx][0].isoformat() if trough_idx is not None else None,
        }

    # ── Reconciliation with ledger ──────────────────────────────────────────

    def reconcile(self) -> dict[str, Any]:
        """Reconcile performance metrics with portfolio ledger.

        Verifies that all calculated metrics are consistent with the
        PortfolioAccount ledger entries.
        """
        from data.portfolio import PortfolioAccount

        account = PortfolioAccount(self.portfolio_id)
        account_summary = account.get_summary()

        # Get calculated metrics
        hist_curve = self._get_historical_equity_curve()
        calc_cagr = self.cagr() if hist_curve else Decimal("0.00")
        calc_dd = self.max_drawdown() if hist_curve else {"max_drawdown": Decimal("0.00")}

        # Ledger values
        ledger = {
            "initial_capital": account_summary.get("initial_capital", Decimal("0.00")),
            "cash": account_summary.get("cash", Decimal("0.00")),
            "long_mv": account_summary.get("long_market_value", Decimal("0.00")),
            "short_mv": account_summary.get("short_market_value", Decimal("0.00")),
            "total_equity": account_summary.get("total_equity", Decimal("0.00")),
            "realized_pnl": account_summary.get("realized_pnl", Decimal("0.00")),
            "unrealized_pnl": account_summary.get("unrealized_pnl", Decimal("0.00")),
            "transaction_costs": account_summary.get("transaction_costs", Decimal("0.00")),
            "borrowing_costs": account_summary.get("borrowing_costs", Decimal("0.00")),
            "gross_exposure": account_summary.get("gross_exposure", Decimal("0.00")),
            "net_exposure": account_summary.get("net_exposure", Decimal("0.00")),
        }

        # Verify equity reconciliation: cash + long - short + unrealized - costs = total_equity
        expected_equity = (
            ledger["cash"]
            + ledger["long_mv"]
            - ledger["short_mv"]
            + ledger["unrealized_pnl"]
            - ledger["transaction_costs"]
            - ledger["borrowing_costs"]
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        reconciliation = {
            "portfolio_id": self.portfolio_id,
            "reconciled": ledger["total_equity"] == expected_equity,
            "expected_total_equity": expected_equity,
            "actual_total_equity": ledger["total_equity"],
            "equity_difference": (expected_equity - ledger["total_equity"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            "cagr": calc_cagr,
            "max_drawdown_pct": calc_dd["max_drawdown"],
            "snapshot_date": account_summary.get("snapshot_date", date.today().isoformat()),
        }

        # Add discrepancy details if not reconciled
        if not reconciliation["reconciled"]:
            reconciliation["discrepancy_details"] = {
                "expected": str(expected_equity),
                "actual": str(ledger["total_equity"]),
                "difference": str(reconciliation["equity_difference"]),
            }

        return reconciliation

    # ── Export helpers ──────────────────────────────────────────────────────

    def to_json(self, include_historical: bool = False) -> dict[str, Any]:
        """Export performance metrics as JSON-serializable dict."""
        core = self.from_account(PortfolioAccount(self.portfolio_id))

        result: dict[str, Any] = {
            "portfolio_id": core["portfolio_id"],
            "snapshot_date": core["snapshot_date"].isoformat() if isinstance(core["snapshot_date"], date) else core["snapshot_date"],
            "initial_capital": float(core["initial_capital"]),
            "cash": float(core["cash"]),
            "long_market_value": float(core["long_mv"]),
            "short_market_value": float(core["short_liability"]),
            "total_equity": float(core["total_equity"]),
            "realized_pnl": float(core["realized_pnl"]),
            "unrealized_pnl": float(core["unrealized_pnl"]),
            "transaction_costs": float(core["transaction_costs"]),
            "borrowing_costs": float(core["borrowing_costs"]),
            "gross_exposure": float(core["gross_exposure"]),
            "net_exposure": float(core["net_exposure"]),
        }

        # Include historical metrics if requested
        if include_historical:
            curve = self._get_historical_equity_curve()
            result["daily_returns"] = self.daily_returns()
            result["cumulative_returns_pct"] = float(self.cumulative_returns())
            result["cagr_pct"] = float(self.cagr())
            dd = self.max_drawdown()
            result["max_drawdown_pct"] = float(dd["max_drawdown"])
            result["peak_date"] = dd.get("peak_date")
            result["trough_date"] = dd.get("trough_date")
            result["equity_curve_dates"] = [p[0].isoformat() for p in curve]
            result["equity_curve_values"] = [float(p[1]) for p in curve]

        return result

    def to_csv(self, include_historical: bool = False) -> str:
        """Export performance metrics as CSV string."""
        core = self.from_account(PortfolioAccount(self.portfolio_id))

        lines = [
            "metric,value",
            f"portfolio_id,{core['portfolio_id']}",
            f"snapshot_date,{core['snapshot_date'].isoformat() if isinstance(core['snapshot_date'], date) else core['snapshot_date']}",
            f"initial_capital,{float(core['initial_capital']):.2f}",
            f"cash,{float(core['cash']):.2f}",
            f"long_market_value,{float(core['long_mv']):.2f}",
            f"short_market_value,{float(core['short_liability']):.2f}",
            f"total_equity,{float(core['total_equity']):.2f}",
            f"realized_pnl,{float(core['realized_pnl']):.2f}",
            f"unrealized_pnl,{float(core['unrealized_pnl']):.2f}",
            f"transaction_costs,{float(core['transaction_costs']):.2f}",
            f"borrowing_costs,{float(core['borrowing_costs']):.2f}",
            f"gross_exposure,{float(core['gross_exposure']):.2f}",
            f"net_exposure,{float(core['net_exposure']):.2f}",
        ]

        if include_historical:
            curve = self._get_historical_equity_curve()
            daily = self.daily_returns()
            lines.append("historical_data")
            lines.append("date,equity,daily_return_pct,cumulative_return_pct")
            for point in curve:
                d, eq = point
                # Find corresponding daily return
                ret_info = next((r for r in daily if r["date"] == d.isoformat()), {"daily_return_pct": 0, "cumulative_return_pct": 0})
                lines.append(f"{d.isoformat()},{float(eq):.2f},{ret_info['daily_return_pct']:.4f},{ret_info['cumulative_return_pct']:.4f}")

        return "\n".join(lines)


# ── Convenience function ────────────────────────────────────────────────────

def performance_report(
    portfolio_id: str = "primary-paper",
    include_historical: bool = False,
    json_output: bool = False,
) -> dict[str, Any] | str:
    """Generate a complete performance report for a portfolio.

    Args:
        portfolio_id: Portfolio identifier
        include_historical: Whether to include historical equity curve data
        json_output: If True, return JSON dict; otherwise return CSV string

    Returns:
        JSON dict or CSV string depending on json_output flag
    """
    calc = PortfolioPerformanceCalculator(portfolio_id)

    if json_output:
        return calc.to_json(include_historical=include_historical)
    else:
        return calc.to_csv(include_historical=include_historical)