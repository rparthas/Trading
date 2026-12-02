"""Tests for strategy health monitoring."""

from datetime import date
from data.health_monitor import StrategyHealthMonitor, StrategyHealthReport, HealthCheckResult


class TestStrategyHealthMonitor:
    def test_run_checks_healthy(self):
        monitor = StrategyHealthMonitor()
        report = monitor.run_checks(
            strategy_version="1.0.0",
            performance_metrics={"max_drawdown": 0.1, "cagr": 0.15, "win_rate": 0.5},
            data_quality={"completeness_pct": 1.0, "issues": []},
            regime_history=[{"regime": "bullish"}],
        )
        assert report.overall_status == "healthy"
        assert len(report.checks) == 4
        assert all(isinstance(c, HealthCheckResult) for c in report.checks)

    def test_run_checks_critical_performance(self):
        monitor = StrategyHealthMonitor()
        report = monitor.run_checks(
            strategy_version="1.0.0",
            performance_metrics={"max_drawdown": 0.6, "cagr": -0.1, "win_rate": 0.3},
            data_quality={"completeness_pct": 1.0, "issues": []},
            regime_history=[],
        )
        assert report.overall_status == "critical"

    def test_run_checks_warning_data_quality(self):
        monitor = StrategyHealthMonitor()
        report = monitor.run_checks(
            strategy_version="1.0.0",
            performance_metrics={"max_drawdown": 0.1, "cagr": 0.15, "win_rate": 0.5},
            data_quality={"completeness_pct": 0.9, "issues": [{"symbol": "TEST"}]},
            regime_history=[],
        )
        assert report.overall_status == "critical"  # data quality critical
