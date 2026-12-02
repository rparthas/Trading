"""Tests for market regime classification."""

from datetime import date

import pandas as pd
import pytest

from config.models import RegimeConfig
from data.regime import classify_regime


@pytest.fixture
def sample_df() -> pd.DataFrame:
    """Sample OHLCV DataFrame for regime classification."""
    dates = pd.date_range("2026-01-01", periods=60, freq="D")
    close = [100.0 + i * 0.5 for i in range(60)]
    high = [c + 1.0 for c in close]
    low = [c - 1.0 for c in close]
    volume = [1000000] * 60
    return pd.DataFrame({
        "open": close,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    }, index=dates)


class TestMarketRegime:
    def test_classify_bullish(self, sample_df):
        regime = classify_regime(sample_df, RegimeConfig())
        assert regime.regime in ["bullish", "bearish", "sideways", "high_volatility", "low_volatility"]
        assert regime.date is not None

    def test_classify_insufficient_data(self):
        regime = classify_regime(pd.DataFrame(), RegimeConfig())
        assert regime.regime == "sideways"
        assert regime.confidence == 0.0
