"""Daily trading and research reports.

Daily report after every completed run.

Include:
- Market summary (date, universe size, data completeness, qualified
  long/short signals, rejected)
- Trading activity (pending/executed/rejected orders, new/closed
  positions)
- Portfolio summary (starting/ending equity, cash, long/short exposure,
  realized/unrealized P&L, daily/cumulative return, costs, borrowing)
- Algorithm diagnostics (top patterns, rejection reasons, distribution,
  risk-limit rejections, data-quality warnings)
- Operational status (run ID, strategy version, config hash, data
  provider, duration, stage failures)

Persist by trading date.

Criteria: every run produces report, Markdown+JSON, failed runs marked,
doesn't modify portfolio state, regeneratable from evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

import json


@dataclass
class DailyReport:
    """Daily trading and research report."""

    trade_date: date
    market_summary: dict[str, Any] = field(default_factory=dict)
    trading_activity: dict[str, Any] = field(default_factory=dict)
    portfolio_summary: dict[str, Any] = field(default_factory=dict)
    algorithm_diagnostics: dict[str, Any] = field(default_factory=dict)
    operational_status: dict[str, Any] = field(default_factory=dict)
    markdown: str = ""
    json: str = ""


class DailyReportGenerator:
    """Generate daily reports from run evidence."""

    def __init__(self) -> None:
        self.reports: dict[date, DailyReport] = {}

    def generate(
        self,
        trade_date: date,
        market_summary: dict[str, Any],
        trading_activity: dict[str, Any],
        portfolio_summary: dict[str, Any],
        algorithm_diagnostics: dict[str, Any],
        operational_status: dict[str, Any],
    ) -> DailyReport:
        """Generate a daily report."""
        report = DailyReport(
            trade_date=trade_date,
            market_summary=market_summary,
            trading_activity=trading_activity,
            portfolio_summary=portfolio_summary,
            algorithm_diagnostics=algorithm_diagnostics,
            operational_status=operational_status,
        )

        # Generate Markdown
        report.markdown = self._to_markdown(report)

        # Generate JSON
        report.json = json.dumps(
            {
                "trade_date": trade_date.isoformat(),
                "market_summary": market_summary,
                "trading_activity": trading_activity,
                "portfolio_summary": portfolio_summary,
                "algorithm_diagnostics": algorithm_diagnostics,
                "operational_status": operational_status,
            },
            indent=2,
            default=str,
        )

        self.reports[trade_date] = report
        return report

    def _to_markdown(self, report: DailyReport) -> str:
        """Convert report to Markdown."""
        lines = [
            f"# Daily Trading Report — {report.trade_date.isoformat()}",
            "",
            "## Market Summary",
            f"- Date: {report.market_summary.get('date', report.trade_date)}",
            f"- Universe size: {report.market_summary.get('universe_size', 0)}",
            f"- Data completeness: {report.market_summary.get('completeness_pct', 0)}%",
            f"- Qualified signals: {report.market_summary.get('qualified', 0)}",
            "",
            "## Trading Activity",
            f"- Pending orders: {report.trading_activity.get('pending', 0)}",
            f"- Executed orders: {report.trading_activity.get('executed', 0)}",
            f"- Rejected orders: {report.trading_activity.get('rejected', 0)}",
            "",
            "## Portfolio Summary",
            f"- Starting equity: {report.portfolio_summary.get('starting_equity', 0)}",
            f"- Ending equity: {report.portfolio_summary.get('ending_equity', 0)}",
            f"- Realized P&L: {report.portfolio_summary.get('realized_pnl', 0)}",
            f"- Unrealized P&L: {report.portfolio_summary.get('unrealized_pnl', 0)}",
            "",
            "## Algorithm Diagnostics",
            f"- Top patterns: {report.algorithm_diagnostics.get('top_patterns', [])}",
            f"- Rejection reasons: {report.algorithm_diagnostics.get('rejection_reasons', {})}",
            "",
            "## Operational Status",
            f"- Run ID: {report.operational_status.get('run_id', 'N/A')}",
            f"- Strategy version: {report.operational_status.get('strategy_version', 'N/A')}",
            f"- Duration: {report.operational_status.get('duration_seconds', 0)}s",
        ]
        return "\n".join(lines)

    def get_report(self, trade_date: date) -> DailyReport | None:
        """Get report for a date."""
        return self.reports.get(trade_date)
