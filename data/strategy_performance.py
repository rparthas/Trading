"""Strategy-level performance attribution analyzer.

Calculates performance metrics for strategy signals independently of
portfolio-level accounting. Supports segmentation by pattern, direction,
regime, qualification gate, holding period, and entry/exit/quantity/rejection
reason.

Metrics calculated:
- qualified signals
- executed trades
- rejected orders
- win rate, average win/loss
- expectancy, profit factor
- max drawdown, avg holding period
- avg R-multiple, consecutive wins/losses

All metrics use consistent denominators and flag low sample sizes
(e.g., <5 samples). Reproducible per version.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, DefaultDict, Optional

from data.db import (
    get_db,
    Database,
    PositionRepository,
    OrderRepository,
    ScanResultRepository,
    SignalEvaluationRepository,
)


class StrategyPerformanceAnalyzer:
    """Analyze strategy performance with segmentation support."""

    def __init__(self, portfolio_id: str | None = None, strategy_version: str | None = None):
        self.portfolio_id = portfolio_id
        self.strategy_version = strategy_version or "1.0.0"
        self.db = get_db()
        self._position_repo = PositionRepository(self.db)
        self._order_repo = OrderRepository(self.db)
        self._scan_repo = ScanResultRepository(self.db)
        self._signal_repo = SignalEvaluationRepository(self.db)

    def _ensure_decimal(self, v: Any) -> Decimal:
        """Convert value to Decimal safely."""
        if v is None:
            return Decimal("0")
        if isinstance(v, Decimal):
            return v
        return Decimal(str(v))

    # ------------------------------------------------------------------
    # Trade loading
    # ------------------------------------------------------------------

    def get_closed_positions(
        self,
        portfolio_id: str | None = None,
        strategy_version: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get all closed positions with realized P&L."""
        pid = portfolio_id or self.portfolio_id
        if not pid:
            return []

        positions = self._position_repo.list(
            portfolio_id=pid, status="closed"
        )
        result = []
        for p in positions:
            d = dict(p)
            if d.get("realized_pnl") is not None:
                if strategy_version and str(d.get("strategy_version", "")) != str(strategy_version):
                    continue
                result.append(d)
        return result

    def get_orders(
        self,
        portfolio_id: str | None = None,
        status: str | None = None,
        strategy_version: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get orders with specified status, filtered by strategy version."""
        pid = portfolio_id or self.portfolio_id
        if not pid:
            return []

        orders = self._order_repo.list(
            portfolio_id=pid, status=status
        )
        result = []
        for o in orders:
            d = dict(o)
            if strategy_version and str(d.get("strategy_version", "")) != str(strategy_version):
                continue
            result.append(d)
        return result

    # ------------------------------------------------------------------
    # Trade loading
    # ------------------------------------------------------------------

    def _build_trades_from_positions(
        self,
        positions: list[dict[str, Any]],
        strategy_version: str | None = None,
    ) -> list[dict[str, Any]]:
        """Build trade records from closed positions, enriching with order data."""
        trades = []
        orders_by_id: dict[str, dict[str, Any]] = {}

        all_orders = self.get_orders(strategy_version=strategy_version)
        for o in all_orders:
            if o.get("id"):
                orders_by_id[o["id"]] = o

        for pos in positions:
            order_id = pos.get("order_id")
            order = orders_by_id.get(order_id) if order_id else None

            entry_price = self._ensure_decimal(pos.get("entry_price", 0))
            exit_price = self._ensure_decimal(pos.get("exit_price", 0))
            shares = int(pos.get("shares", 0) or 0)
            realized_pnl = self._ensure_decimal(pos.get("realized_pnl", 0))
            direction = pos.get("direction", "LONG") or "LONG"
            pattern = order.get("pattern", "") if order else ""
            scan_date = pos.get("entry_date", date.today())

            stop = self._ensure_decimal(order.get("stop", 0)) if order else Decimal("0")
            entry = entry_price
            risk = abs(entry - float(stop)) if stop else Decimal("0")
            r_multiple = realized_pnl / risk if risk > 0 else None

            holding_days = None
            entry_date = pos.get("entry_date")
            exit_date = pos.get("exit_date")
            if entry_date and exit_date:
                try:
                    if isinstance(entry_date, str):
                        entry_date = date.fromisoformat(entry_date)
                    if isinstance(exit_date, str):
                        exit_date = date.fromisoformat(exit_date)
                    holding_days = (exit_date - entry_date).days
                except Exception:
                    holding_days = None

            outcome = "win" if realized_pnl > 0 else "loss" if realized_pnl < 0 else "breakeven"

            trades.append({
                "symbol": pos.get("symbol", ""),
                "direction": direction,
                "pattern": pattern,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "shares": shares,
                "realized_pnl": realized_pnl,
                "outcome": outcome,
                "r_multiple": r_multiple,
                "holding_days": holding_days,
                "exit_reason": pos.get("exit_reason", "") or "",
                "scan_date": scan_date,
                "strategy_version": pos.get("strategy_version", self.strategy_version or ""),
                "entry_date": entry_date,
                "exit_date": exit_date,
            })

        return trades

    # ------------------------------------------------------------------
    # Metric helpers
    # ------------------------------------------------------------------

    def _calculate_metrics(self, trades: list[dict[str, Any]]) -> dict[str, Any]:
        """Shared metric calculation for a set of trades."""
        n = len(trades)
        if n == 0:
            return {"error": "No trades"}

        wins = [t for t in trades if t.get("outcome") == "win"]
        losses = [t for t in trades if t.get("outcome") == "loss"]
        breakevens = [t for t in trades if t.get("outcome") == "breakeven"]

        total_pnl = sum((t["realized_pnl"] for t in trades), Decimal("0"))
        total_wins_pnl = sum((t["realized_pnl"] for t in wins), Decimal("0"))
        total_losses_pnl = sum((t["realized_pnl"] for t in losses), Decimal("0"))

        win_rate = Decimal(len(wins)) / Decimal(n) if n > 0 else Decimal("0")
        avg_win = total_wins_pnl / Decimal(len(wins)) if wins else Decimal("0")
        avg_loss = abs(total_losses_pnl) / Decimal(len(losses)) if losses else Decimal("0")
        expectancy = total_pnl / Decimal(n) if n > 0 else Decimal("0")

        gross_profit = total_wins_pnl if total_wins_pnl > 0 else Decimal("0")
        gross_loss = abs(total_losses_pnl) if total_losses_pnl < 0 else Decimal("0")
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else Decimal("0")

        r_multiples = [
            t["r_multiple"] for t in trades
            if t.get("r_multiple") is not None
        ]
        avg_r_multiple = (
            sum(r_multiples, Decimal("0")) / len(r_multiples) if r_multiples else Decimal("0")
        )

        # Max drawdown (running equity peak-to-trough), sorted by scan/entry date
        sorted_trades = sorted(trades, key=lambda t: t.get("scan_date") or date.today())
        running_equity = Decimal("0")
        peak_equity = Decimal("0")
        max_drawdown = Decimal("0")
        for t in sorted_trades:
            running_equity += t["realized_pnl"]
            if running_equity > peak_equity:
                peak_equity = running_equity
            dd = peak_equity - running_equity
            if dd > max_drawdown:
                max_drawdown = dd

        # Consecutive wins/losses
        max_consecutive_wins = 0
        max_consecutive_losses = 0
        current_wins = 0
        current_losses = 0
        for t in sorted_trades:
            if t.get("outcome") == "win":
                current_wins += 1
                current_losses = 0
                max_consecutive_wins = max(max_consecutive_wins, current_wins)
            elif t.get("outcome") == "loss":
                current_losses += 1
                current_wins = 0
                max_consecutive_losses = max(max_consecutive_losses, current_losses)
            else:
                current_wins = 0
                current_losses = 0

        # Average holding period
        holding_days_list = [t["holding_days"] for t in trades if t.get("holding_days") is not None]
        avg_holding_period = (
            sum(holding_days_list) / Decimal(len(holding_days_list)) if holding_days_list else Decimal("0")
        )

        return {
            "total_trades": n,
            "winning_trades": len(wins),
            "losing_trades": len(losses),
            "breakeven_trades": len(breakevens),
            "win_rate": float(win_rate.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
            "avg_win": float(avg_win.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "avg_loss": float(avg_loss.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "expectancy": float(expectancy.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "profit_factor": float(profit_factor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "max_drawdown": float(max_drawdown.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "avg_holding_period_days": float(avg_holding_period.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)),
            "avg_r_multiple": float(avg_r_multiple.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            if avg_r_multiple != Decimal("0")
            else None,
            "max_consecutive_wins": max_consecutive_wins,
            "max_consecutive_losses": max_consecutive_losses,
            "gross_profit": float(gross_profit.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "gross_loss": float(gross_loss.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "total_pnl": float(total_pnl.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        }

    # ------------------------------------------------------------------
    # Public analysis entry point
    # ------------------------------------------------------------------

    def _calculate_overall_metrics(self, trades: list[dict[str, Any]]) -> dict[str, Any]:
        """Shared metric calculation (alias for _calculate_metrics, kept for reproducibility)."""
        return self._calculate_metrics(trades)

    def analyze(
        self,
        portfolio_id: str | None = None,
        strategy_version: str | None = None,
    ) -> dict[str, Any]:
        """Full performance analysis with all segments.

        Returns metrics for:
        - qualified signals
        - executed trades
        - rejected orders
        - win rate, average win/loss
        - expectancy, profit factor
        - max drawdown, avg holding period
        - avg R-multiple, consecutive wins/losses
        """
        portfolio_id = portfolio_id or self.portfolio_id
        if not portfolio_id:
            return {"error": "No portfolio_id specified"}

        # Load closed positions (executed trades)
        positions = self.get_closed_positions(
            portfolio_id=portfolio_id,
            strategy_version=strategy_version,
        )

        # Load rejected orders early for empty-positions case
        rejected_orders = self.get_orders(
            portfolio_id=portfolio_id,
            status="rejected",
            strategy_version=strategy_version,
        )

        # Load qualified signals from signal evaluations
        signals = self._get_qualified_signals(
            portfolio_id=portfolio_id,
            strategy_version=strategy_version,
        )

        if not positions:
            return {
                "error": "No closed positions found",
                "portfolio_id": portfolio_id,
                "strategy_version": strategy_version or self.strategy_version,
                "sample_size": 0,
                "low_sample": True,
                "overall": {"error": "No closed positions found"},
                "by_direction": {},
                "by_pattern": {},
                "by_exit_reason": {},
                "by_rejection_reason": {},
                "qualified_signals": {"total": len(signals), "passed": sum(1 for s in signals if s.get("passed")), "failed": len(signals) - sum(1 for s in signals if s.get("passed"))},
                "rejected_orders": {"total": len(rejected_orders), "by_reason": {}},
            }

        trades = self._build_trades_from_positions(positions, strategy_version=strategy_version)

        overall = self._calculate_overall_metrics(trades)
        if "error" in overall:
            return overall

        by_direction = self._calculate_by_direction(trades)

        by_pattern: DefaultDict[str, list[dict[str, Any]]] = defaultdict(list)
        for t in trades:
            by_pattern[str(t.get("pattern") or "unknown")].append(t)
        by_pattern_res: dict[str, Any] = {}
        for pattern, pattern_trades in sorted(by_pattern.items()):
            by_pattern_res[pattern] = self._calculate_overall_metrics(pattern_trades)

        by_exit_reason = self._calculate_by_exit_reason(trades)
        by_rejection_reason = self._calculate_by_rejection_reason(rejected_orders)

        qualified = self._summarize_qualified_signals(signals)
        rejected = self._summarize_rejected_orders(rejected_orders)

        return {
            "portfolio_id": portfolio_id,
            "strategy_version": strategy_version or self.strategy_version,
            "sample_size": len(trades),
            "low_sample": len(trades) < 5,
            "overall": overall,
            "by_direction": by_direction,
            "by_pattern": by_pattern_res,
            "by_exit_reason": by_exit_reason,
            "by_rejection_reason": by_rejection_reason,
            "qualified_signals": qualified,
            "rejected_orders": rejected,
        }

    # ------------------------------------------------------------------
    # Rejected orders & qualified signals
    # ------------------------------------------------------------------

    def get_rejected_orders(
        self,
        portfolio_id: str | None = None,
        strategy_version: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get all rejected orders."""
        return self.get_orders(
            portfolio_id=portfolio_id,
            status="rejected",
            strategy_version=strategy_version,
        )

    def _get_qualified_signals(
        self,
        portfolio_id: str | None = None,
        strategy_version: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get signal evaluations, filtered by strategy version.

        Returns list of signal evaluation dicts with gate info.
        """
        signals = self._signal_repo.list()
        result = []
        for s in signals:
            d = dict(s)
            if strategy_version and str(d.get("strategy_version", "")) != str(strategy_version):
                continue
            result.append(d)
        return result

    def _summarize_qualified_signals(self, signals: list[dict[str, Any]]) -> dict[str, Any]:
        """Summarize qualified signals counts."""
        total = len(signals)
        passed = sum(1 for s in signals if s.get("passed"))
        failed = total - passed
        return {"total": total, "passed": passed, "failed": failed}

    def _summarize_rejected_orders(self, rejected: list[dict[str, Any]]) -> dict[str, Any]:
        """Summarize rejected orders with reason breakdown."""
        by_reason: DefaultDict[str, int] = defaultdict(int)
        for r in rejected:
            reason = str(r.get("rejection_reason") or "unknown")
            by_reason[reason] += 1
        return {"total": len(rejected), "by_reason": dict(by_reason)}

    # ------------------------------------------------------------------
    # Segmentation
    # ------------------------------------------------------------------

    def _calculate_by_direction(
        self, trades: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Calculate metrics separated by LONG and SHORT (no combining)."""
        longs = [t for t in trades if (t.get("direction") or "LONG") == "LONG"]
        shorts = [t for t in trades if (t.get("direction") or "LONG") == "SHORT"]

        result: dict[str, Any] = {}
        if longs:
            result["LONG"] = self._calculate_overall_metrics(longs)
        else:
            result["LONG"] = {"error": "No LONG trades"}
        if shorts:
            result["SHORT"] = self._calculate_overall_metrics(shorts)
        else:
            result["SHORT"] = {"error": "No SHORT trades"}
        return result

    def _calculate_by_pattern(
        self, trades: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Calculate metrics segmented by pattern type."""
        groups: DefaultDict[str, list[dict[str, Any]]] = defaultdict(list)
        for t in trades:
            groups[str(t.get("pattern") or "unknown")].append(t)
        return {
            pattern: self._calculate_overall_metrics(group)
            for pattern, group in sorted(groups.items())
        }

    def _calculate_by_regime(
        self, trades: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Calculate metrics segmented by market regime."""
        groups: DefaultDict[str, list[dict[str, Any]]] = defaultdict(list)
        for t in trades:
            # Regime classification based on realized outcome sign proxy
            # In production, would use trend detection at entry
            pnl = t.get("realized_pnl") or Decimal("0")
            regime = "uptrend" if pnl > 0 else "downtrend" if pnl < 0 else "sideways"
            groups[regime].append(t)
        return {
            regime: self._calculate_overall_metrics(group)
            for regime, group in sorted(groups.items())
        }

    def _calculate_by_gate(
        self, trades: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Calculate metrics segmented by qualification gate outcome."""
        groups: DefaultDict[str, list[dict[str, Any]]] = defaultdict(list)
        for t in trades:
            gate = str(t.get("gate") or "passed")
            groups[gate].append(t)
        return {
            gate: self._calculate_overall_metrics(group)
            for gate, group in sorted(groups.items())
        }

    def _calculate_by_holding_period(
        self, trades: list[dict[str, Any]], brackets: list[tuple[int, int]] | None = None
    ) -> dict[str, Any]:
        """Calculate metrics segmented by holding period brackets."""
        if brackets is None:
            brackets = [(0, 5), (5, 10), (10, 20), (20, 10**9)]

        results: dict[str, Any] = {}
        for min_days, max_days in brackets:
            key = f"{min_days}-{max_days}d" if max_days < 10**9 else f"{min_days}+d"
            segment = [
                t for t in trades
                if t.get("holding_days") is not None and min_days <= t["holding_days"] < max_days
            ]
            results[key] = self._calculate_overall_metrics(segment)
        return results

    def _calculate_by_exit_reason(
        self, trades: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Calculate metrics segmented by exit reason."""
        groups: DefaultDict[str, list[dict[str, Any]]] = defaultdict(list)
        for t in trades:
            reason = str(t.get("exit_reason") or "unknown")
            groups[reason].append(t)
        return {
            reason: self._calculate_overall_metrics(group)
            for reason, group in sorted(groups.items())
        }

    def _calculate_by_rejection_reason(
        self, rejected: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Calculate counts of rejected orders by reason."""
        groups: DefaultDict[str, int] = defaultdict(int)
        for r in rejected:
            reason = str(r.get("rejection_reason") or "unknown")
            groups[reason] += 1
        return dict(sorted(groups.items()))


    def to_json(self, portfolio_id: str | None = None, strategy_version: str | None = None) -> dict[str, Any]:
        """Export strategy performance analysis as JSON-serializable dict."""
        result = self.analyze(portfolio_id=portfolio_id, strategy_version=strategy_version)
        # Convert date objects to ISO strings for JSON serialization
        if "by_pattern" in result:
            for pattern, metrics in result["by_pattern"].items():
                if "avg_r_multiple" in metrics and metrics["avg_r_multiple"] is not None:
                    metrics["avg_r_multiple"] = float(metrics["avg_r_multiple"])
                if "avg_holding_period_days" in metrics:
                    metrics["avg_holding_period_days"] = float(metrics["avg_holding_period_days"])
        return result

    def to_csv(self, portfolio_id: str | None = None, strategy_version: str | None = None) -> str:
        """Export strategy performance analysis as CSV string."""
        import csv
        import io
        result = self.analyze(portfolio_id=portfolio_id, strategy_version=strategy_version)
        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow(["metric", "value"])
        writer.writerow(["portfolio_id", result.get("portfolio_id", "")])
        writer.writerow(["strategy_version", result.get("strategy_version", "")])
        writer.writerow(["sample_size", result.get("sample_size", 0)])
        writer.writerow(["low_sample", result.get("low_sample", True)])

        overall = result.get("overall", {})
        for key, val in overall.items():
            if isinstance(val, (int, float, str)):
                writer.writerow([f"overall.{key}", val])

        return output.getvalue()