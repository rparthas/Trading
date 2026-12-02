"""Tests for daily reports."""

from datetime import date
from data.daily_reports import DailyReportGenerator
import json


class TestDailyReports:
    def test_generate_report(self):
        gen = DailyReportGenerator()
        report = gen.generate(
            trade_date=date(2026, 12, 2),
            market_summary={"date": "2026-12-02", "universe_size": 100, "completeness_pct": 100.0, "qualified": 5},
            trading_activity={"pending": 1, "executed": 1, "rejected": 2},
            portfolio_summary={"starting_equity": 500000.0, "ending_equity": 501000.0, "realized_pnl": 1000.0},
            algorithm_diagnostics={"top_patterns": ["bull_flag"], "rejection_reasons": {"rsi": 2}},
            operational_status={"run_id": "run-1", "strategy_version": "1.0.0", "duration_seconds": 30},
        )
        assert report.trade_date == date(2026, 12, 2)
        assert "Daily Trading Report" in report.markdown
        parsed = json.loads(report.json)
        assert parsed["trade_date"] == "2026-12-02"

    def test_get_report(self):
        gen = DailyReportGenerator()
        report = gen.generate(
            trade_date=date(2026, 12, 2),
            market_summary={},
            trading_activity={},
            portfolio_summary={},
            algorithm_diagnostics={},
            operational_status={},
        )
        assert gen.get_report(date(2026, 12, 2)) is not None
        assert gen.get_report(date(2026, 12, 3)) is None
