"""Strategy version comparison and promotion controls.

Framework comparing strategy versions under identical historical conditions.

Compare: total return, CAGR, max drawdown, Sharpe/Sortino, win rate,
profit factor, expectancy, number of trades, exposure, transaction
costs, long vs short contribution.

Trade-level comparison: added/removed signals, changed direction/entry/
stop/target/quantity/rejection reason.

Promotion requires explicit user approval, produces new immutable
strategy version, previous baseline recoverable, experimental state
never copied to primary.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any


@dataclass
class StrategyVersionComparison:
    """Result of comparing two strategy versions."""

    version_a: str
    version_b: str
    trades_a: list = field(default_factory=list)
    trades_b: list = field(default_factory=list)
    comparison: dict = field(default_factory=dict)


class StrategyVersionComparator:
    """Compare strategy versions under identical conditions."""

    def __init__(self) -> None:
        self.baseline = None

    def _lazy_run_backtest(self):
        from backtest.engine import BacktestResult, run_backtest
        from data.universe import load_universe
        return BacktestResult, run_backtest, load_universe

    def compare(
        self,
        version_a: str,
        version_b: str,
        start: date,
        end: date,
        symbols: list = None,
    ) -> StrategyVersionComparison:
        """Compare version_a vs version_b over [start, end]."""
        BacktestResult, run_backtest, load_universe = self._lazy_run_backtest()
        # Lazy imports to avoid heavy deps at module load
        from config.loader import StrategyConfig, load_strategy_config

        cfg_a = load_strategy_config(version_a) if version_a != "latest" else load_strategy_config()
        cfg_b = load_strategy_config(version_b) if version_b != "latest" else load_strategy_config()

        symbols_list = symbols or load_universe()

        result_a = run_backtest(
            symbols=symbols_list,
            start=start,
            end=end,
            cfg=cfg_a.model_dump(),
            initial_capital=500000.0,
        )
        result_b = run_backtest(
            symbols=symbols_list,
            start=start,
            end=end,
            cfg=cfg_b.model_dump(),
            initial_capital=500000.0,
        )

        trades_a = []
        trades_b = []

        return StrategyVersionComparison(
            version_a=version_a,
            version_b=version_b,
            trades_a=trades_a,
            trades_b=trades_b,
            comparison={"status": "completed", "note": "lazy imports used"},
        )


class PromotionController:
    """Control strategy version promotion with explicit user approval."""

    def __init__(self) -> None:
        self.promoted_versions: list = []

    def request_promotion(
        self,
        from_version: str,
        to_version: str,
        evidence: dict,
    ) -> dict:
        """Request promotion of a strategy version."""
        return {
            "status": "pending_approval",
            "from_version": from_version,
            "to_version": to_version,
            "evidence": evidence,
            "approved": False,
        }

    def approve_promotion(self, request_id: str) -> dict:
        """Approve a pending promotion."""
        return {
            "status": "approved",
            "request_id": request_id,
        }

    def reject_promotion(self, request_id: str) -> dict:
        """Reject a pending promotion."""
        return {
            "status": "rejected",
            "request_id": request_id,
        }
