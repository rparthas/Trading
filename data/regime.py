"""Deterministic market-regime classification for research.

Classifies market regimes using historical index data and explainable
technical rules. Regimes: Bullish, Bearish, Sideways, High volatility,
Low volatility.

Design constraints:
- Diagnostic only — must NOT change trade qualification/execution
- Reproducible classifications
- Only past info used (no future leakage)
- Separate long/short evaluation
- Configurable rules
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

from config.models import RegimeConfig


@dataclass
class MarketRegime:
    """Market regime classification for a single date."""

    date: date
    regime: str  # bullish, bearish, sideways, high_volatility, low_volatility
    confidence: float  # 0-1
    indicators: dict[str, Any]
    explanation: str


def _calculate_adx(df: pd.DataFrame, period: int = 14) -> float:
    """Calculate ADX (Average Directional Index)."""
    if len(df) < period + 1:
        return 0.0
    highs = df["high"].astype(float)
    lows = df["low"].astype(float)
    closes = df["close"].astype(float)
    plus_dm = (highs - highs.shift(1)).abs()
    minus_dm = (lows - lows.shift(1)).abs()
    tr = (highs - lows).abs()
    tr = tr.replace(0, 1e-10)
    plus_dm = plus_dm.replace(0, 1e-10)
    minus_dm = minus_dm.replace(0, 1e-10)
    plus_di = plus_dm / tr
    minus_di = minus_dm / tr
    plus_di = plus_di * period / (plus_di + minus_di)
    minus_di = minus_di * period / (plus_di + minus_di)
    adx = (plus_di - minus_di).abs().rolling(window=period).mean()
    return float(adx.iloc[-1]) if not adx.empty else 0.0


def _calculate_rsi(closes: pd.Series, period: int = 14) -> float:
    """Calculate RSI (Relative Strength Index)."""
    if len(closes) < period + 1:
        return 50.0
    delta = closes.diff()
    gain = delta.where(delta > 0, 0.0).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=period).mean()
    rs = gain.iloc[-1] / loss.iloc[-1] if loss.iloc[-1] > 0 else float("inf")
    rsi = 100 - (100 / (1 + rs)) if rs != float("inf") else 50.0
    return float(rsi)


def _calculate_sma(values: pd.Series, period: int) -> float:
    """Calculate Simple Moving Average."""
    if len(values) < period:
        return float("nan")
    return float(values.rolling(window=period).mean().iloc[-1])


def _calculate_atr(df: pd.DataFrame, period: int = 14) -> float:
    """Calculate Average True Range."""
    if len(df) < period:
        return 0.0
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)
    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean().iloc[-1]
    return float(atr) if not pd.isna(atr) else 0.0


def classify_regime(df: pd.DataFrame, regime_cfg: RegimeConfig) -> MarketRegime:
    """Classify market regime for the most recent bar in df.

    Args:
        df: OHLCV DataFrame for the index
        regime_cfg: Regime thresholds

    Returns:
        MarketRegime with regime, confidence, indicators, explanation
    """
    if df is None or df.empty:
        return MarketRegime(
            date=date.today(),
            regime="sideways",
            confidence=0.0,
            indicators={},
            explanation="insufficient_data",
        )

    latest = df.iloc[-1]
    close = float(latest["close"])
    atr = _calculate_atr(df)
    atr_pct = atr / close * 100 if close > 0 else 0.0
    rsi = _calculate_rsi(df["close"].astype(float))
    adx = _calculate_adx(df)
    sma50 = _calculate_sma(df["close"].astype(float), 50)
    sma200 = _calculate_sma(df["close"].astype(float), 200)

    # Volatility regimes
    if atr_pct > regime_cfg.high_volatility_atr_pct:
        regime = "high_volatility"
    elif atr_pct < regime_cfg.low_volatility_atr_pct:
        regime = "low_volatility"
    elif adx < regime_cfg.adx_sideways_threshold:
        regime = "sideways"
    elif sma50 > sma200 and rsi > regime_cfg.bullish_rsi_threshold and adx > regime_cfg.adx_trend_threshold:
        regime = "bullish"
    elif sma50 < sma200 and rsi < regime_cfg.bearish_rsi_threshold and adx > regime_cfg.adx_trend_threshold:
        regime = "bearish"
    else:
        regime = "sideways"

    explanation = f"ADX={adx:.1f}, RSI={rsi:.1f}, ATR%={atr_pct:.2f}, SMA50={sma50:.2f}, SMA200={sma200:.2f}"

    return MarketRegime(
        date=df.index[-1].date() if hasattr(df.index[-1], "date") else date.today(),
        regime=regime,
        confidence=0.7,
        indicators={
            "adx": round(adx, 2),
            "rsi": round(rsi, 2),
            "atr_pct": round(atr_pct, 2),
            "sma50": round(sma50, 2) if not pd.isna(sma50) else None,
            "sma200": round(sma200, 2) if not pd.isna(sma200) else None,
        },
        explanation=explanation,
    )


def classify_series(
    df: pd.DataFrame,
    regime_cfg: RegimeConfig,
) -> list[MarketRegime]:
    """Classify regime for each row in the series (rolling)."""
    results = []
    for i in range(len(df)):
        window = df.iloc[: i + 1]
        results.append(classify_regime(window, regime_cfg))
    return results
