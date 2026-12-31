"""Pure candle feature extraction contract tests."""

import json

import pandas as pd

from patterns.features import extract_candle_features
from patterns.schema import Availability, ReasonCode


def _features(value):
    return {feature.name: feature for feature in value}


def test_anatomy_identities_and_direction():
    features = _features(extract_candle_features({"open": 10, "high": 15, "low": 8, "close": 13}))
    assert features["range"].value == 7
    assert features["body_size"].value == 3
    assert features["upper_shadow"].value == 2
    assert features["lower_shadow"].value == 2
    assert features["body_ratio"].value == 3 / 7
    assert features["upper_shadow_ratio"].value == 2 / 7
    assert features["lower_shadow_ratio"].value == 2 / 7
    assert features["range_pct"].value == 7 / 13 * 100
    assert features["direction"].value == "bullish"


def test_direction_includes_bearish_and_doji_and_zero_range_is_finite():
    bearish = _features(extract_candle_features({"open": 12, "high": 14, "low": 9, "close": 10}))
    assert bearish["direction"].value == "bearish"
    flat = _features(extract_candle_features({"open": 10, "high": 10, "low": 10, "close": 10}))
    assert flat["direction"].value == "doji"
    for key in ("range", "body_size", "upper_shadow", "lower_shadow"):
        assert flat[key].value == 0
    for key in ("body_ratio", "upper_shadow_ratio", "lower_shadow_ratio"):
        assert flat[key].value is None
        assert flat[key].availability is Availability.UNAVAILABLE
        assert flat[key].reason.code is ReasonCode.NOT_APPLICABLE

    zero_close = _features(extract_candle_features({"open": -1, "high": 1, "low": -1, "close": 0}))
    assert zero_close["range_pct"].value is None
    assert zero_close["range_pct"].reason.code is ReasonCode.NOT_APPLICABLE


def test_malformed_and_nonfinite_ohlc_are_unavailable_with_reason():
    for candle, code in (
        ({"open": 10, "high": 9, "low": 8, "close": 9}, ReasonCode.INVALID),
        ({"open": 10, "high": 12, "low": 8, "close": float("nan")}, ReasonCode.INVALID),
        ({"open": 10, "high": 12, "low": 8}, ReasonCode.MISSING),
    ):
        features = _features(extract_candle_features(candle))
        assert features["body_size"].availability is Availability.UNAVAILABLE
        assert features["body_size"].reason.code is code
        assert features["direction"].value is None


def test_missing_zero_and_insufficient_volume_are_explicit():
    candle = {"open": 10, "high": 12, "low": 9, "close": 11}
    missing = _features(extract_candle_features(candle))
    assert missing["volume_ratio"].reason.code is ReasonCode.MISSING
    empty = _features(extract_candle_features(pd.DataFrame(columns=["open", "high", "low", "close", "volume"])))
    assert empty["volume"].reason.code is ReasonCode.INSUFFICIENT_DATA

    short = pd.DataFrame([dict(candle, volume=5), dict(candle, volume=0)])
    insufficient = _features(extract_candle_features(short, volume_period=2))
    assert insufficient["volume"].value == 0
    assert insufficient["volume_ratio"].reason.code is ReasonCode.INSUFFICIENT_DATA

    enough = pd.DataFrame([dict(candle, volume=0), dict(candle, volume=0), dict(candle, volume=3)])
    zero_average = _features(extract_candle_features(enough, volume_period=2))
    assert zero_average["volume"].value == 3
    assert zero_average["volume_ratio"].reason.code is ReasonCode.INVALID

    nonfinite_latest = pd.DataFrame([dict(candle, volume=2), dict(candle, volume=float("inf"))])
    invalid = _features(extract_candle_features(nonfinite_latest, volume_period=3))
    assert invalid["volume"].availability is Availability.UNAVAILABLE
    assert invalid["volume"].reason.code is ReasonCode.INVALID
    assert invalid["volume_ratio"].reason.code is ReasonCode.INVALID


def test_volume_ratio_and_feature_serialization_are_deterministic():
    candle = {"open": 10, "high": 12, "low": 9, "close": 11}
    bars = pd.DataFrame([dict(candle, volume=v) for v in (2, 4, 9)])
    first = extract_candle_features(bars, volume_period=2)
    second = extract_candle_features(bars, volume_period=2)
    assert first == second
    assert _features(first)["volume_ratio"].value == 3
    encoded = json.dumps([feature.model_dump(mode="json") for feature in first], sort_keys=True, separators=(",", ":"))
    assert encoded == json.dumps([feature.model_dump(mode="json") for feature in second], sort_keys=True, separators=(",", ":"))
    assert [item.name for item in first] == sorted(item.name for item in first)
