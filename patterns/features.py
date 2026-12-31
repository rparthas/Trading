"""Deterministic, strategy independent candle feature extraction."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import pandas as pd

from patterns.schema import Availability, Feature, Reason, ReasonCode


_OHLC_FIELDS = ("open", "high", "low", "close")


def _unavailable(name: str, code: ReasonCode, message: str, field: str | None = None) -> Feature:
    return Feature(
        name=name,
        value=None,
        availability=Availability.UNAVAILABLE,
        reason=Reason(code=code, message=message, field=field),
    )


def _latest_row(bars: pd.DataFrame | Mapping[str, Any]) -> Mapping[str, Any] | None:
    if isinstance(bars, pd.DataFrame):
        return None if bars.empty else bars.iloc[-1]
    return bars


def extract_candle_features(
    bars: pd.DataFrame | Mapping[str, Any], *, volume_period: int = 10
) -> tuple[Feature, ...]:
    """Extract latest-bar anatomy and relative volume as stable schema records.

    No feature applies a pattern threshold or implies a trade decision. Missing
    or invalid inputs are represented explicitly through ``Availability`` and
    ``Reason`` rather than encoded as numeric sentinels.
    """
    if volume_period < 1:
        raise ValueError("volume_period must be at least 1")

    row = _latest_row(bars)
    features: dict[str, Feature] = {}
    values: dict[str, float] = {}
    issue: tuple[ReasonCode, str, str | None] | None = None

    if row is None:
        issue = (ReasonCode.INSUFFICIENT_DATA, "no candle data", None)
    else:
        for field in _OHLC_FIELDS:
            if field not in row:
                issue = (ReasonCode.MISSING, f"missing OHLC field: {field}", field)
                break
            try:
                value = float(row[field])
            except (TypeError, ValueError):
                issue = (ReasonCode.INVALID, f"OHLC field is not numeric: {field}", field)
                break
            if not math.isfinite(value):
                issue = (ReasonCode.INVALID, f"OHLC field is not finite: {field}", field)
                break
            values[field] = value

        if issue is None:
            o, h, low, c = (values[field] for field in _OHLC_FIELDS)
            if h < low or not (low <= o <= h) or not (low <= c <= h):
                issue = (ReasonCode.INVALID, "OHLC prices violate low/high bounds", "ohlc")

    anatomy_names = (
        "range", "body_size", "upper_shadow", "lower_shadow", "body_ratio",
        "upper_shadow_ratio", "lower_shadow_ratio", "range_pct", "direction",
    )
    if issue is not None:
        code, message, field = issue
        for name in anatomy_names:
            features[name] = _unavailable(name, code, message, field)
    else:
        o, h, low, c = (values[field] for field in _OHLC_FIELDS)
        candle_range = h - low
        body = abs(c - o)
        upper = h - max(o, c)
        lower = min(o, c) - low
        body_ratio = body / candle_range if candle_range else None
        upper_ratio = upper / candle_range if candle_range else None
        lower_ratio = lower / candle_range if candle_range else None
        range_pct = candle_range / c * 100.0 if c != 0 else None
        direction = "bullish" if c > o else "bearish" if c < o else "doji"
        computed = {
            "range": candle_range,
            "body_size": body,
            "upper_shadow": upper,
            "lower_shadow": lower,
        }
        features.update({name: Feature(name=name, value=value) for name, value in computed.items()})
        for name, value, applicable, field in (
            ("body_ratio", body_ratio, candle_range != 0, "range"),
            ("upper_shadow_ratio", upper_ratio, candle_range != 0, "range"),
            ("lower_shadow_ratio", lower_ratio, candle_range != 0, "range"),
            ("range_pct", range_pct, c != 0, "close"),
        ):
            features[name] = (
                Feature(name=name, value=value)
                if applicable
                else _unavailable(name, ReasonCode.NOT_APPLICABLE, f"{name} is undefined for this candle", field)
            )
        features["direction"] = Feature(name="direction", value=direction)

    # Volume is independent of OHLC validity. Its ratio compares the latest
    # observation with the immediately preceding `volume_period` bars.
    if not isinstance(bars, pd.DataFrame) or "volume" not in bars.columns:
        features["volume"] = _unavailable("volume", ReasonCode.MISSING, "volume data missing", "volume")
        features["volume_ratio"] = _unavailable("volume_ratio", ReasonCode.MISSING, "volume data missing", "volume")
    elif len(bars) == 0:
        features["volume"] = _unavailable("volume", ReasonCode.INSUFFICIENT_DATA, "no volume data", "volume")
        features["volume_ratio"] = _unavailable("volume_ratio", ReasonCode.INSUFFICIENT_DATA, "no volume data", "volume")
    else:
        try:
            latest_volume = float(bars["volume"].iloc[-1])
            if not math.isfinite(latest_volume) or latest_volume < 0:
                raise ValueError("volume values must be finite and non-negative")
            features["volume"] = Feature(name="volume", value=latest_volume)
            if len(bars) < volume_period + 1:
                features["volume_ratio"] = _unavailable(
                    "volume_ratio", ReasonCode.INSUFFICIENT_DATA,
                    f"volume ratio requires {volume_period} prior bars", "volume",
                )
                return tuple(features[name] for name in sorted(features))
            prior = [float(item) for item in bars["volume"].iloc[-(volume_period + 1):-1]]
            if any(not math.isfinite(item) for item in prior):
                raise ValueError("volume values must be finite")
            if any(item < 0 for item in prior):
                raise ValueError("volume values cannot be negative")
            average = sum(prior) / volume_period
            if average == 0:
                features["volume_ratio"] = _unavailable(
                    "volume_ratio", ReasonCode.INVALID, "prior average volume is zero", "volume"
                )
            else:
                features["volume_ratio"] = Feature(name="volume_ratio", value=latest_volume / average)
        except (TypeError, ValueError):
            features["volume"] = _unavailable("volume", ReasonCode.INVALID, "volume must be finite and non-negative", "volume")
            features["volume_ratio"] = _unavailable("volume_ratio", ReasonCode.INVALID, "volume must be finite and non-negative", "volume")

    return tuple(features[name] for name in sorted(features))
