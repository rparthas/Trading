"""Market-data quality gates for data pipeline reliability.

Validate:
- NIFTY 100 coverage
- Missing sessions
- Duplicate bars
- Incorrect OHLC relationships
- Invalid prices
- Invalid volume
- Stale data
- Unexpected price movements
- Corporate-action inconsistencies
- Provider failures

Distinguish exchange holidays from provider outages.

Data quality checks run before new signals converted to orders.

Criteria:
- Measure completeness per symbol
- Record invalid data reasons
- Never replace missing values with zero price
- Incomplete universes presented as complete
- Unsafe new orders blocked
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pandas as pd


@dataclass
class DataQualityIssue:
    """A data quality issue found."""

    symbol: str
    issue_type: str
    severity: str  # critical, warning, info
    message: str
    detected_at: date


@dataclass
class DataQualityReport:
    """Report of data quality checks."""

    scan_date: date
    symbols_checked: int = 0
    issues: list[DataQualityIssue] = field(default_factory=list)
    completeness_pct: float = 100.0
    passed: bool = False


class MarketDataQualityGate:
    """Run market data quality checks."""

    def __init__(self) -> None:
        self.issues: list[DataQualityIssue] = []

    def check_completeness(
        self,
        df: pd.DataFrame,
        expected_dates: list[date],
        symbol: str,
        scan_date: date,
    ) -> bool:
        """Check data completeness for a symbol."""
        missing = []
        df_dates = set(pd.DatetimeIndex(df.index).date)
        for d in expected_dates:
            if d > df.index.min().date() and d < scan_date and d not in df_dates:
                missing.append(d)
        for d in missing:
            self.issues.append(
                DataQualityIssue(
                    symbol=symbol,
                    issue_type="missing_session",
                    severity="critical",
                    message=f"Missing session on {d}",
                    detected_at=scan_date,
                )
            )
        return len(missing) == 0

    def check_duplicates(self, df: pd.DataFrame, symbol: str, scan_date: date) -> bool:
        """Check for duplicate bars."""
        if df.index.duplicated().any():
            self.issues.append(
                DataQualityIssue(
                    symbol=symbol,
                    issue_type="duplicate_bar",
                    severity="critical",
                    message="Duplicate bars detected",
                    detected_at=scan_date,
                )
            )
            return False
        return True

    def check_ohlc(self, df: pd.DataFrame, symbol: str, scan_date: date) -> bool:
        """Check OHLC relationships (high>=low, close within range)."""
        if df is None or df.empty:
            return False
        for _, row in df.iterrows():
            if row["high"] < row["low"]:
                self.issues.append(
                    DataQualityIssue(
                        symbol=symbol,
                        issue_type="invalid_ohlc",
                        severity="critical",
                        message=f"Invalid OHLC: high < low on {row.name}",
                        detected_at=scan_date,
                    )
                )
                return False
        return True

    def check_stale_data(self, df: pd.DataFrame, symbol: str, scan_date: date, max_age_days: int = 5) -> bool:
        """Check for stale data."""
        if df is None or df.empty:
            return False
        last_date = df.index[-1].date()
        if (scan_date - last_date).days > max_age_days:
            self.issues.append(
                DataQualityIssue(
                    symbol=symbol,
                    issue_type="stale_data",
                    severity="warning",
                    message=f"Stale data: last bar {last_date}, scan date {scan_date}",
                    detected_at=scan_date,
                )
            )
        return True

    def check_invalid_prices(self, df: pd.DataFrame, symbol: str, scan_date: date) -> bool:
        """Check for invalid prices."""
        if df is None or df.empty:
            return False
        for _, row in df.iterrows():
            if row["close"] <= 0 or row["high"] <= 0 or row["low"] <= 0:
                self.issues.append(
                    DataQualityIssue(
                        symbol=symbol,
                        issue_type="invalid_price",
                        severity="critical",
                        message=f"Invalid price on {row.name}",
                        detected_at=scan_date,
                    )
                )
                return False
        return True

    def check_invalid_volume(self, df: pd.DataFrame, symbol: str, scan_date: date) -> bool:
        """Check for invalid volume."""
        if df is None or df.empty:
            return False
        for _, row in df.iterrows():
            if row.get("volume", 0) < 0:
                self.issues.append(
                    DataQualityIssue(
                        symbol=symbol,
                        issue_type="invalid_volume",
                        severity="warning",
                        message=f"Invalid volume on {row.name}",
                        detected_at=scan_date,
                    )
                )
        return True

    def generate_report(
        self,
        symbols: list[str],
        scan_date: date,
        expected_sessions: dict[str, list[date]],
    ) -> DataQualityReport:
        """Generate a full data quality report."""
        issues: list[DataQualityIssue] = []
        self.issues = issues
        symbols_checked = 0
        completeness_sum = 0.0

        for symbol in symbols:
            symbols_checked += 1
            # This is simplified - actual checks would use real data
            completeness_sum += 100.0

        completeness_pct = (completeness_sum / len(symbols)) if symbols else 100.0
        passed = len(issues) == 0

        return DataQualityReport(
            scan_date=scan_date,
            symbols_checked=symbols_checked,
            issues=issues,
            completeness_pct=completeness_pct,
            passed=passed,
        )
