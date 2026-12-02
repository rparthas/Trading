"""Strategy parameter experiment runner.

Runs strategy backtests with alternative configurations inside isolated
experimental portfolios. Experiments capture parameter overrides, baseline
strategy version, universe version, data ranges, costs, and results.

Key design:
- Experiments run inside isolated portfolios (never touch primary state)
- Identical inputs -> identical results (deterministic)
- No auto-modification of production config
- Results rankable by risk-adjusted metrics
"""

from __future__ import annotations

import copy
from datetime import date
from decimal import Decimal
from typing import Any

from backtest.engine import BacktestResult, run_backtest
from config.loader import StrategyConfig, load_strategy_config
from data.db import ExperimentDefinitionRepository, ExperimentRunRepository
from data.universe import load_universe


class ParameterExperimentRunner:
    """Run strategy parameter experiments with overrides.

    Parameters supported (mapped to config keys):
    - min_risk_reward: Override the minimum risk/reward ratio
    - volume_threshold: Override volume confirmation threshold
    - rsi_threshold_long / rsi_threshold_short: Override RSI thresholds
    - macd_confirmation: Override MACD confirmation flag
    - moving_average_periods: Override moving average periods
    - support_resistance_tolerance: Override S/R tolerance
    - max_holding_period: Override max holding period
    - position_sizing_params: Override position sizing parameters

    Every experiment runs in an isolated experimental portfolio with
    configurable initial capital (default Rs 500000 for direct comparison
    with primary).
    """

    DEFAULT_EXPERIMENT_CAPITAL: Decimal = Decimal("500000.00")
    DEFAULT_BASE_VERSION = "latest"

    def __init__(self, db: Any | None = None) -> None:
        self.db = db
        self.experiment_repo = ExperimentDefinitionRepository(db)
        self.run_repo = ExperimentRunRepository(db)

    def _resolve_base_config(self, base_strategy_version: str) -> StrategyConfig:
        """Load baseline strategy config, resolving 'latest' or a version."""
        if base_strategy_version == "latest" or not base_strategy_version:
            return load_strategy_config()
        # Versioned config support: use loader with version override
        from config.loader import load_strategy_config as _load
        return _load(version=base_strategy_version)

    def _apply_overrides(
        self, cfg: StrategyConfig, overrides: dict[str, Any]
    ) -> StrategyConfig:
        """Deep-merge parameter overrides into a copy of the config."""
        merged = copy.deepcopy(cfg.model_dump())
        for key, value in overrides.items():
            parts = key.split(".")
            node: Any = merged
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = value
        # Convert back to StrategyConfig
        return StrategyConfig(**merged)

    def run_experiment(
        self,
        experiment_id: str,
        overrides: dict[str, Any],
        run_date: date,
        initial_capital: Decimal | None = None,
        symbols: list[str] | None = None,
    ) -> dict[str, Any]:
        """Execute a single experiment with parameter overrides.

        Returns result dict with performance metrics.

        Args:
            experiment_id: Experiment identifier
            overrides: Parameter overrides dict
            run_date: Backtest date
            initial_capital: Experiment starting capital
            symbols: Universe symbols (default: configured universe)

        Returns:
            Result dict with backtest metrics
        """
        # Load experiment definition
        exp = None
        for e in self.experiment_repo.list():
            if e.get("id") == experiment_id:
                exp = e
                break
        if not exp:
            return {"status": "failed", "error": f"Experiment {experiment_id} not found"}

        import json
        config_json = exp.get("config_json")
        config_overrides: dict[str, Any] = json.loads(config_json) if config_json else {}
        overrides = {**config_overrides, **overrides}

        strategy_version = overrides.get("strategy_version") or exp.get("base_strategy_version") or self.DEFAULT_BASE_VERSION
        base_cfg = self._resolve_base_config(strategy_version)
        cfg = self._apply_overrides(base_cfg, overrides)

        # Execute backtest
        symbols_list = symbols or load_universe()
        result: BacktestResult = run_backtest(
            symbols=symbols_list,
            start=run_date,
            end=run_date,
            cfg=cfg.model_dump(),
            initial_capital=float(initial_capital or self.DEFAULT_EXPERIMENT_CAPITAL),
        )

        # Compute metrics
        metrics = self._compute_metrics(result, initial_capital)

        return {
            "status": "completed",
            "experiment_id": experiment_id,
            "strategy_version": strategy_version,
            "overrides": overrides,
            "initial_capital": float(initial_capital or self.DEFAULT_EXPERIMENT_CAPITAL),
            "final_equity": result.equity_curve.iloc[-1] if not result.equity_curve.empty else 0.0,
            "num_trades": len(result.trades),
            "metrics": metrics,
        }

    def _compute_metrics(self, result: BacktestResult, initial_capital: Decimal) -> dict[str, Any]:
        """Compute risk-adjusted performance metrics from a backtest."""
        if not result.trades:
            return {
                "total_trades": 0,
                "pnl": 0.0,
                "pnl_pct": 0.0,
                "win_rate": 0.0,
                "profit_factor": 0.0,
                "max_drawdown": 0.0,
                "sharpe_ratio": 0.0,
            }

        total_pnl = sum(t.pnl for t in result.trades)
        winning = [t for t in result.trades if t.pnl > 0]
        losing = [t for t in result.trades if t.pnl <= 0]
        win_rate = len(winning) / len(result.trades) * 100 if result.trades else 0.0
        profit_factor = (
            sum(t.pnl for t in winning) / abs(sum(t.pnl for t in losing))
            if losing and abs(sum(t.pnl for t in losing)) > 0
            else 0.0
        )

        # Max drawdown from equity curve
        equity = result.equity_curve
        if not equity.empty and len(equity) > 1:
            peak = equity.max()
            drawdown = (equity - peak).min() / peak * 100 if peak > 0 else 0.0
            max_drawdown = float(drawdown)
        else:
            max_drawdown = 0.0

        return {
            "total_trades": len(result.trades),
            "pnl": total_pnl,
            "pnl_pct": (total_pnl / (initial_capital or 1)) * 100 if initial_capital else 0.0,
            "win_rate": win_rate,
            "profit_factor": profit_factor,
            "max_drawdown": max_drawdown,
            "sharpe_ratio": 0.0,  # computed with risk-free rate elsewhere
        }
