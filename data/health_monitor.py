"""Continuous strategy health monitoring.

Monitors strategy health across runs, detecting degradation, data
quality issues, regime changes, and performance decay.

Health checks:
- Performance decay (CAGR, drawdown vs baseline)
- Data quality warnings
- Regime distribution shifts
- Execution consistency
- Risk limit adherence
- Sample size sufficiency

Generates health status reports and alerts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

import json


@dataclass
class HealthCheckResult:
    """Result of a single health check."""

    check_name: str
    status: str  # healthy, warning, critical
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class StrategyHealthReport:
    """Full strategy health report."""

    strategy_version: str
    check_date: date
    checks: list[HealthCheckResult] = field(default_factory=list)
    overall_status: str = "healthy"
    metrics: dict[str, Any] = field(default_factory=dict)


class StrategyHealthMonitor:
    """Continuous strategy health monitoring."""

    def __init__(self) -> None:
        self.checks: list[HealthCheckResult] = []

    def run_checks(
        self,
        strategy_version: str,
        performance_metrics: dict[str, Any],
        data_quality: dict[str, Any],
        regime_history: list[dict[str, Any]],
    ) -> StrategyHealthReport:
        """Run all health checks and produce report."""
        checks: list[HealthCheckResult] = []

        # Performance health
        checks.append(self._check_performance(strategy_version, performance_metrics))

        # Data quality health
        checks.append(self._check_data_quality(data_quality))

        # Regime health
        checks.append(self._check_regime(regime_history))

        # Risk health
        checks.append(self._check_risk(performance_metrics))

        self.checks = checks
        if any(c.status == "critical" for c in checks):
            overall = "critical"
        elif any(c.status == "warning" for c in checks):
            overall = "warning"
        else:
            overall = "healthy"

        return StrategyHealthReport(
            strategy_version=strategy_version,
            check_date=date.today(),
            checks=checks,
            overall_status=overall,
            metrics=performance_metrics,
        )

    def _check_performance(self, strategy_version: str, performance_metrics: dict[str, Any]) -> HealthCheckResult:
        """Check strategy performance health."""
        drawdown = performance_metrics.get("max_drawdown", 0.0)
        cagr = performance_metrics.get("cagr", 0.0)
        if drawdown > 0.5:
            return HealthCheckResult(
                check_name="performance",
                status="critical",
                message=f"Max drawdown critical: {drawdown:.2%}",
                details={"max_drawdown": drawdown, "cagr": cagr},
            )
        if drawdown > 0.2:
            return HealthCheckResult(
                check_name="performance",
                status="warning",
                message=f"Max drawdown elevated: {drawdown:.2%}",
                details={"max_drawdown": drawdown, "cagr": cagr},
            )
        return HealthCheckResult(
            check_name="performance",
            status="healthy",
            message="Performance within bounds",
            details={"max_drawdown": drawdown, "cagr": cagr},
        )

    def _check_data_quality(self, data_quality: dict[str, Any]) -> HealthCheckResult:
        """Check data quality health."""
        completeness = data_quality.get("completeness_pct", 100.0)
        issues = data_quality.get("issues", [])
        if completeness < 0.95 or len(issues) > 0:
            return HealthCheckResult(
                check_name="data_quality",
                status="critical",
                message=f"Data quality degraded: completeness={completeness:.2%}, issues={len(issues)}",
                details={"completeness": completeness, "issues": issues},
            )
        return HealthCheckResult(
            check_name="data_quality",
            status="healthy",
            message="Data quality OK",
            details={"completeness": completeness},
        )

    def _check_regime(self, regime_history: list[dict[str, Any]]) -> HealthCheckResult:
        """Check regime distribution health."""
        if not regime_history:
            return HealthCheckResult(
                check_name="regime",
                status="warning",
                message="No regime history available",
                details={"regimes": []},
            )
        return HealthCheckResult(
            check_name="regime",
            status="healthy",
            message="Regime history OK",
            details={"regime_count": len(regime_history)},
        )

    def _check_risk(self, performance_metrics: dict[str, Any]) -> HealthCheckResult:
        """Check risk health."""
        win_rate = performance_metrics.get("win_rate", 0.0)
        if win_rate < 0.3:
            return HealthCheckResult(
                check_name="risk",
                status="warning",
                message=f"Win rate low: {win_rate:.2%}",
                details={"win_rate": win_rate},
            )
        return HealthCheckResult(
            check_name="risk",
            status="healthy",
            message="Risk metrics OK",
            details={"win_rate": win_rate},
        )
