"""Tests for market data quality gates."""

from datetime import date
from data.data_quality import MarketDataQualityGate, DataQualityReport
import pandas as pd


class TestDataQuality:
    def test_check_completeness(self):
        gate = MarketDataQualityGate()
        expected = [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3)]
        idx = pd.date_range("2026-01-01", periods=3, freq="D")
        df = pd.DataFrame({"open": [100.0]*3, "high": [101.0]*3, "low": [99.0]*3, "close": [100.5]*3, "volume": [1000]*3}, index=idx)
        passed = gate.check_completeness(df, expected, "TEST", date(2026, 1, 3))
        assert passed is True

    def test_check_duplicates(self):
        gate = MarketDataQualityGate()
        idx = pd.DatetimeIndex(["2026-01-01", "2026-01-01", "2026-01-02"])
        df = pd.DataFrame({"open": [100.0]*3, "high": [101.0]*3, "low": [99.0]*3, "close": [100.5]*3, "volume": [1000]*3}, index=idx)
        passed = gate.check_duplicates(df, "TEST", date(2026, 1, 2))
        assert passed is False

    def test_check_ohlc(self):
        gate = MarketDataQualityGate()
        idx = pd.DatetimeIndex(["2026-01-01"])
        df = pd.DataFrame({"open": [100.0], "high": [90.0], "low": [95.0], "close": [100.5], "volume": [1000]}, index=idx)
        passed = gate.check_ohlc(df, "TEST", date(2026, 1, 1))
        assert passed is False
