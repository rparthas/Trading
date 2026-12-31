"""Observation adapter for every configured baseline candle detection.

The legacy detector intentionally returns one result.  This module exposes
all matching observations (including overlaps and neutral shapes) while
keeping a compatibility selector with the legacy decision semantics.
"""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Any

import pandas as pd

from models.trade import Direction, PatternResult
from patterns.asof import prepare_as_of_bars
from patterns.candle_utils import (
    body_ratio, is_bearish, is_bullish, lower_shadow_ratio, range_pct,
    shadow_to_body_ratio, upper_shadow_ratio,
)
from patterns.detect import _standalone_allowed
from patterns.multi_candle import _body_bounds, _engulf_pct
from patterns.schema import Evidence, Feature, Observation, PatternSchema, Provenance
from patterns.single_candle import _global_range_ok
from patterns.trend import detect_prior_trend


BASELINE_OBSERVATIONS_ENABLED_FOR_QUALIFICATION = False
BASELINE_OBSERVATIONS_VERSION = "baseline-observations-v1"


def _timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return None
    try:
        stamp = pd.Timestamp(value)
        if stamp.tzinfo is None:
            stamp = stamp.tz_localize(timezone.utc)
        return stamp.to_pydatetime()
    except (TypeError, ValueError):
        return None


def _record(
    result: PatternResult,
    *,
    start: int,
    end: int,
    bars: pd.DataFrame,
    source: str,
) -> PatternSchema:
    features = tuple(Feature(name=name, value=value) for name, value in sorted(result.validation.items()))
    evidence = tuple(Evidence(feature_id=f.id, source=source, detail=f"{result.pattern}:{f.name}={f.value}") for f in features)
    keys = tuple(str(bars.index[i]) for i in range(start, end + 1)) if len(bars.index) else ()
    observation = Observation(
        pattern=result.pattern, direction=result.direction, strength=result.strength,
        candle_index=end, entry_reference=result.entry_reference, stop_reference=result.stop_reference,
        legacy_candle_index=result.candle_index,
        feature_ids=tuple(f.id for f in features), evidence_ids=tuple(e.id for e in evidence),
        source_bar_keys=keys, source_bar_range=(start, end),
    )
    return PatternSchema(
        observation=observation, features=features, evidence=evidence,
        provenance=Provenance(
            source=source, detector_version=BASELINE_OBSERVATIONS_VERSION,
            data_timestamp=_timestamp(bars.index[end]) if len(bars.index) else None,
            observed_at=_timestamp(bars.index[end]) if len(bars.index) else None,
            available_at=(
                _timestamp(bars.index[end]).replace(hour=23, minute=59, second=59, microsecond=999999)
                if len(bars.index) and _timestamp(bars.index[end]) else None
            ),
            attributes={"qualification_enabled": "false"},
        ),
    )


def _single_candidates(df: pd.DataFrame, cfg: dict[str, Any]) -> list[PatternResult]:
    if df.empty:
        return []
    candle = df.iloc[-1]
    if not _global_range_ok(candle, cfg):
        return []
    trend = detect_prior_trend(df)
    patterns = cfg["patterns"]
    output: list[PatternResult] = []
    br, usr, lsr = body_ratio(candle), upper_shadow_ratio(candle), lower_shadow_ratio(candle)
    validation = {"body_ratio": br, "upper_shadow_ratio": usr, "lower_shadow_ratio": lsr}
    for name, direction in (("bullish_marubozu", Direction.LONG), ("bearish_marubozu", Direction.SHORT)):
        pcfg = patterns[name]
        trend_ok = pcfg.get("prior_trend", "any") == "any" or trend == pcfg["prior_trend"]
        exceptions = set(cfg.get("global", {}).get("prior_trend", {}).get("exceptions", []))
        trend_ok = trend_ok or name in exceptions
        side_ok = is_bullish(candle) if direction == Direction.LONG else is_bearish(candle)
        if trend_ok and side_ok and br >= pcfg["min_body_ratio"] and usr <= pcfg["upper_shadow_max_ratio"] and lsr <= pcfg["lower_shadow_max_ratio"]:
            output.append(PatternResult(pattern=name, direction=direction, strength=min(br / pcfg["min_body_ratio"], 1.0), candle_index=-1,
                entry_reference=float(candle["close"] if pcfg["entry"] == "close" else candle[pcfg["entry"]]),
                stop_reference=float(candle["low"] if pcfg["stop"] == "low" else candle["high"]), validation=validation))
    lsb, usb = shadow_to_body_ratio(candle, "lower"), shadow_to_body_ratio(candle, "upper")
    hammer_validation = {"lower_shadow_to_body": lsb, "upper_shadow_ratio": usr, "lower_shadow_ratio": lsr}
    for name, direction, required_trend, shape_ok in (
        ("hammer", Direction.LONG, "downtrend", is_bullish(candle) or br < .3),
        ("hanging_man", Direction.SHORT, "uptrend", True),
        ("shooting_star", Direction.SHORT, "uptrend", is_bearish(candle) or br < .3),
    ):
        pcfg = patterns[name]
        if trend != required_trend or not shape_ok:
            continue
        if name in ("hammer", "hanging_man"):
            valid = lsb >= pcfg["lower_shadow_to_body_min"] and usr <= pcfg["upper_shadow_max_ratio"]
            strength = min(lsb / pcfg["lower_shadow_to_body_min"], 1.0)
        else:
            valid = usb >= pcfg["upper_shadow_to_body_min"] and lsr <= pcfg["lower_shadow_max_ratio"]
            strength = min(usb / pcfg["upper_shadow_to_body_min"], 1.0)
        if valid:
            v = dict(hammer_validation)
            if name == "shooting_star": v["upper_shadow_to_body"] = usb
            output.append(PatternResult(pattern=name, direction=direction, strength=strength, candle_index=-1,
                entry_reference=float(candle["close"]), stop_reference=float(candle["low"] if direction == Direction.LONG else candle["high"]), validation=v))
    for name, valid, strength in (
        ("doji", br <= patterns["doji"]["body_max_ratio"], 1.0 - br / patterns["doji"]["body_max_ratio"]),
        ("spinning_top", br <= patterns["spinning_top"]["body_max_ratio"] and abs(usr - lsr) <= patterns["spinning_top"]["shadow_balance_tolerance"],
         1.0 - abs(usr - lsr) / patterns["spinning_top"]["shadow_balance_tolerance"]),
    ):
        if valid:
            output.append(PatternResult(pattern=name, direction=Direction.NEUTRAL, strength=strength, candle_index=-1,
                entry_reference=float(candle["close"]), stop_reference=float(candle["low"]), validation=validation))
    return output


def _multi_candidates(df: pd.DataFrame, cfg: dict[str, Any]) -> list[PatternResult]:
    if len(df) < 2 or not _global_range_ok(df.iloc[-1], cfg):
        return []
    trend, patterns = detect_prior_trend(df), cfg["patterns"]
    p1, p2 = df.iloc[-2], df.iloc[-1]
    p1_lo, p1_hi = _body_bounds(p1); p2_lo, p2_hi = _body_bounds(p2)
    engulf, inside = p2_lo <= p1_lo and p2_hi >= p1_hi, p2_hi <= p1_hi and p2_lo >= p1_lo
    pct = _engulf_pct(p1, p2); mid = (p1["open"] + p1["close"]) / 2.0
    pairs: list[tuple[str, Direction, float, float]] = []
    if trend == "downtrend" and is_bearish(p1) and is_bullish(p2):
        if engulf: pairs.append(("bullish_engulfing", Direction.LONG, .75, float(min(p1["low"], p2["low"]))))
        if inside: pairs.append(("bullish_harami", Direction.LONG, .75, float(min(p1["low"], p2["low"]))))
        c = patterns["piercing_pattern"]
        if p2["open"] < p1["close"] and p2["close"] > mid and c["p2_engulf_pct_min"] <= pct <= c["p2_engulf_pct_max"]:
            pairs.append(("piercing_pattern", Direction.LONG, pct / 100.0, float(min(p1["low"], p2["low"]))))
    if trend == "uptrend" and is_bullish(p1) and is_bearish(p2):
        if engulf: pairs.append(("bearish_engulfing", Direction.SHORT, .75, float(max(p1["high"], p2["high"]))))
        if inside: pairs.append(("bearish_harami", Direction.SHORT, .75, float(max(p1["high"], p2["high"]))))
        c = patterns["dark_cloud_cover"]
        if p2["open"] > p1["close"] and p2["close"] < mid and c["p2_engulf_pct_min"] <= pct <= c["p2_engulf_pct_max"]:
            pairs.append(("dark_cloud_cover", Direction.SHORT, pct / 100.0, float(max(p1["high"], p2["high"]))))
    result = [PatternResult(pattern=name, direction=direction, strength=strength, candle_index=-1,
        entry_reference=float(p2["close"]), stop_reference=stop,
        validation={"engulf_pct": pct, "body_engulfed": float(engulf), "body_inside": float(inside)}) for name, direction, strength, stop in pairs]
    if len(df) >= 3:
        a, b, c = df.iloc[-3], df.iloc[-2], df.iloc[-1]
        shape = _single_candidates(pd.DataFrame([b]), cfg)
        allowed = {x.pattern for x in shape if x.pattern in patterns["morning_star"]["p2_types"]}
        p2_type = "doji" if "doji" in allowed else "spinning_top" if "spinning_top" in allowed else None
        if trend == "downtrend" and is_bearish(a) and p2_type and b["high"] < a["low"] and c["low"] > b["high"] and c["close"] > a["open"]:
            result.append(PatternResult(pattern="morning_star", direction=Direction.LONG, strength=.85, candle_index=-1,
                entry_reference=float(c["close"]), stop_reference=float(min(a["low"], b["low"], c["low"])),
                validation={"p2_type": 1.0 if p2_type == "doji" else .5, "gap_down": 1.0, "gap_up": 1.0}))
        if trend == "uptrend" and is_bullish(a) and p2_type and b["low"] > a["high"] and c["high"] < b["low"] and c["close"] < a["open"]:
            result.append(PatternResult(pattern="evening_star", direction=Direction.SHORT, strength=.85, candle_index=-1,
                entry_reference=float(c["close"]), stop_reference=float(max(a["high"], b["high"], c["high"])),
                validation={"p2_type": 1.0 if p2_type == "doji" else .5, "gap_up": 1.0, "gap_down": 1.0}))
    return result


def detect_baseline_observations(bars: pd.DataFrame, config: dict[str, Any], *, as_of: date | str | None = None) -> tuple[PatternSchema, ...]:
    """Return every matching configured baseline observation in stable order."""
    prepared = prepare_as_of_bars(bars, as_of).bars if as_of is not None else bars.copy()
    if prepared.empty:
        return ()
    last = len(prepared) - 1
    multi = _multi_candidates(prepared, config)
    single = _single_candidates(prepared, config)
    records = []
    for item in (*multi, *single):
        span = 3 if item.pattern in {"morning_star", "evening_star"} else 2 if item in multi else 1
        records.append(_record(item, start=max(0, last - span + 1), end=last, bars=prepared, source="baseline_candles"))
    records.sort(key=lambda item: (item.observation.source_bar_range or (0, 0), item.observation.pattern, item.observation.id))
    return tuple(records)


def select_compatible_observation(observations: tuple[PatternSchema, ...] | list[PatternSchema], config: dict[str, Any]) -> PatternSchema | None:
    """Apply detect_best_pattern's multi-first and neutral standalone rules."""
    available = list(observations)
    multi_names = {"bullish_engulfing", "bearish_engulfing", "bullish_harami", "bearish_harami", "piercing_pattern", "dark_cloud_cover", "morning_star", "evening_star"}
    # Match _two_candle_patterns' append order, followed by _three_candle_patterns.
    multi_order = {name: rank for rank, name in enumerate((
        "bullish_engulfing", "bearish_engulfing", "bullish_harami", "bearish_harami",
        "piercing_pattern", "dark_cloud_cover", "morning_star", "evening_star",
    ))}
    multi = [item for item in available if item.observation.pattern in multi_names and item.observation.direction != Direction.NEUTRAL]
    if multi:
        return max(multi, key=lambda item: (item.observation.strength, -multi_order[item.observation.pattern]))
    single = [item for item in available if item.observation.pattern not in multi_names]
    eligible = [item for item in single if item.observation.direction != Direction.NEUTRAL or _standalone_allowed(item.observation.pattern, config)]
    single_order = {name: rank for rank, name in enumerate((
        "bullish_marubozu", "bearish_marubozu", "hammer", "hanging_man",
        "shooting_star", "doji", "spinning_top",
    ))}
    return max(eligible, key=lambda item: (item.observation.strength, -single_order[item.observation.pattern])) if eligible else None


def detect_best_baseline_observation(bars: pd.DataFrame, config: dict[str, Any], *, as_of: date | str | None = None) -> PatternSchema | None:
    """Compatibility entry point returning the legacy-selected typed record."""
    return select_compatible_observation(detect_baseline_observations(bars, config, as_of=as_of), config)
