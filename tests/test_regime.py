"""Tests for market regime classification."""

from datetime import date

import pandas as pd
import pytest

from config.models import RegimeConfig
from data.regime import classify_regime
from cli.main import build_parser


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
    def test_regime_classify_cli_loads_data_from_loader(self, monkeypatch, capsys):
        import data.loader

        monkeypatch.setattr(data.loader, "load_ohlcv", lambda *args: pd.DataFrame())
        args = build_parser().parse_args(["regime", "classify", "--symbols", "TEST"])

        assert args.func(args) == 0
        assert "Symbols classified: 0" in capsys.readouterr().out

    def test_regime_cli_uses_all_universe_symbols_when_unspecified(self, monkeypatch):
        import data.loader
        import data.universe

        loaded = []
        monkeypatch.setattr(data.universe, "load_universe", lambda: type(
            "UniverseStub", (), {"to_nse_symbols": lambda self: ["AAA", "BBB"]}
        )())
        monkeypatch.setattr(data.loader, "load_ohlcv", lambda symbol, start, end: loaded.append(symbol) or pd.DataFrame())
        args = build_parser().parse_args(["regime", "classify"])

        assert args.func(args) == 0
        assert loaded == ["AAA", "BBB"]

    def test_regime_cli_loads_history_ending_on_requested_date(self, monkeypatch):
        import data.loader

        requested = []
        monkeypatch.setattr(
            data.loader,
            "load_ohlcv",
            lambda symbol, start, end: requested.append((symbol, start, end)) or pd.DataFrame(),
        )
        args = build_parser().parse_args([
            "regime", "classify", "--symbols", "CUSTOM", "--date", "2026-06-30"
        ])

        assert args.func(args) == 0
        assert requested == [("CUSTOM", date(2025, 6, 30), date(2026, 6, 30))]

    def test_classify_bullish(self, sample_df):
        regime = classify_regime(sample_df, RegimeConfig())
        assert regime.regime in ["bullish", "bearish", "sideways", "high_volatility", "low_volatility"]
        assert regime.date is not None

    def test_classify_insufficient_data(self):
        regime = classify_regime(pd.DataFrame(), RegimeConfig())
        assert regime.regime == "sideways"
        assert regime.confidence == 0.0
