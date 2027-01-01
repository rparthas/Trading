"""Trade qualification engine — gated checks per strategy.yaml."""

from __future__ import annotations

import json
import math
from datetime import date, datetime, time, timezone

import pandas as pd

from indicators.macd import compute_macd, macd_signal
from indicators.rsi import compute_rsi
from models.trade import (
    Decision,
    Direction,
    GateResult,
    GateType,
    RejectionReason,
    TradeAnalysis,
)
from patterns.detect import detect_best_pattern
from patterns.structure import detect_structure_observations
from patterns.lifecycles import detect_lifecycle_observations
from patterns.dow import detect_dow_patterns
from patterns.support_resistance import find_support_resistance_zones, stop_aligned
from patterns.trend import detect_prior_trend
from patterns.volume import volume_ratio
from patterns.schema import (
    Evidence,
    EvidenceStatus,
    Feature,
    Observation,
    PatternSchema,
    PatternStatus,
    Provenance,
    Reason,
    ReasonCode,
    from_pattern_result,
)
from strategy.risk import calc_rr, calc_target_from_sr


BASELINE_POLICY = "baseline-v1"
FEATURE_POLICY = "detector-features-v1"


def _qualification_pattern(df: pd.DataFrame, cfg: dict, scan_date: date):
    """Select a causal policy candidate; baseline remains the explicit default."""
    policy = cfg.get("strategy_policy", BASELINE_POLICY)
    if policy == BASELINE_POLICY:
        return detect_best_pattern(df, cfg), policy
    if policy != FEATURE_POLICY:
        raise ValueError(f"unknown strategy_policy: {policy}")

    from patterns.asof import prepare_as_of_bars
    df = prepare_as_of_bars(df, scan_date).bars

    # Existing candle candidates retain priority. Experimental features add
    # qualified directional candidates only when no candle result exists.
    candle = detect_best_pattern(df, cfg)

    structure = detect_structure_observations(df, as_of=scan_date)
    lifecycle = detect_lifecycle_observations(df, as_of=scan_date)
    observations = (*structure, *lifecycle)
    allowed = {
        "trend_structure", "protected_low_break", "protected_high_break", "bos_up", "bos_down",
        "support_resistance_zone", "pullback_depth",
    }
    candidates = [item for item in observations
                  if item.observation.pattern in allowed
                  and item.observation.direction in {Direction.LONG, Direction.SHORT}
                  and all(evidence.status == EvidenceStatus.CONFIRMED for evidence in item.evidence)
                  and item.provenance.available_at is not None
                  and item.provenance.available_at.date() <= scan_date
                  and not any(reason.code in {ReasonCode.INVALID, ReasonCode.OTHER}
                              for reason in item.observation.reasons)]
    if not candidates:
        return candle, policy
    # Stable and auditable priority: confirmed BOS, protected-level break,
    # then current structure state; directional ties resolve by pattern name.
    priority = {"bos_up": 0, "bos_down": 0, "protected_low_break": 1,
                "protected_high_break": 1, "pullback_depth": 2,
                "support_resistance_zone": 3, "trend_structure": 4}
    selected = sorted(candidates, key=lambda item: (
        priority[item.observation.pattern], item.observation.pattern,
        item.provenance.available_at, item.observation.id,
    ))[0]
    if candle is not None:
        return candle, policy

    from models.trade import PatternResult
    observation = selected.observation
    entry = float(df.iloc[-1]["close"])
    if observation.pattern == "trend_structure":
        # Structure-only candidate uses the latest confirmed opposing pivot
        # as its invalidation reference, falling back closed if unavailable.
        pivots = [o for o in structure if o.observation.pattern in {"swing_high", "swing_low"}]
        opposing = "swing_low" if observation.direction == Direction.LONG else "swing_high"
        levels = [o.observation.entry_reference for o in pivots if o.observation.pattern == opposing]
        if not levels:
            return None, policy
        stop = levels[-1]
    elif observation.pattern == "support_resistance_zone":
        bound = "zone_lower" if observation.direction == Direction.LONG else "zone_upper"
        stop = next(float(feature.value) for feature in selected.features if feature.name == bound)
    elif observation.pattern == "pullback_depth":
        stop = next(float(feature.value) for feature in selected.features if feature.name == "impulse_start")
    else:
        stop = observation.entry_reference
    if not math.isfinite(entry) or not math.isfinite(stop) or entry <= 0 or stop <= 0:
        return None, policy
    if observation.direction == Direction.LONG and stop >= entry:
        return None, policy
    if observation.direction == Direction.SHORT and stop <= entry:
        return None, policy
    return PatternResult(pattern=observation.pattern, direction=observation.direction,
                         strength=observation.strength, candle_index=len(df) - 1,
                         entry_reference=entry, stop_reference=stop, validation={}), policy


def _gate_type(cfg: dict, gate_name: str) -> GateType:
    gate_cfg = cfg.get("gates", {}).get(gate_name, {})
    raw = gate_cfg.get("type", "mandatory")
    return GateType.CONFIRMATORY if raw == "confirmatory" else GateType.MANDATORY


def _first_failed_mandatory(gate_results: list[GateResult]) -> GateResult | None:
    for g in gate_results:
        if g.gate_type == GateType.MANDATORY and not g.passed:
            return g
    return None


def _prior_trend_ok(pattern_name: str, pattern_cfg: dict, trend: str, cfg: dict) -> bool:
    exceptions = set(cfg.get("global", {}).get("prior_trend", {}).get("exceptions", []))
    if pattern_name in exceptions:
        return True
    required = pattern_cfg.get("prior_trend", "any")
    if required == "any":
        return True
    return trend == required


def _rsi_confirms(direction: Direction, rsi: float | None) -> bool:
    if rsi is None:
        return False
    if direction == Direction.LONG:
        return 40 <= rsi <= 70
    if direction == Direction.SHORT:
        return 30 <= rsi <= 60
    return False


def _macd_confirms(direction: Direction, label: str) -> bool:
    if direction == Direction.LONG:
        return label == "bullish"
    if direction == Direction.SHORT:
        return label == "bearish"
    return False


def _zone_for_level(zones: list[tuple[float, float]], level: float | None) -> tuple[float, float] | None:
    if level is None:
        return None
    for zone in zones:
        if zone[0] <= level <= zone[1]:
            return zone
    return (level * 0.995, level * 1.005)


def _attach_gate_evidence(schema: PatternSchema, gates: list[GateResult]) -> tuple[PatternSchema, list[GateResult]]:
    """Link every evaluated gate to deterministic, typed evidence."""
    features = list(schema.features)
    evidence = list(schema.evidence)
    linked: list[GateResult] = []
    for gate in gates:
        detail = {
            "passed": gate.passed,
            "value": gate.value,
            "threshold": gate.threshold,
            "message": gate.message,
        }
        feature = Feature(
            name=f"qualification_gate:{gate.gate}",
            value=json.dumps(detail, sort_keys=True, separators=(",", ":"), default=str),
            unit="gate_result",
        )
        item = Evidence(
            feature_id=feature.id,
            source="strategy_qualification",
            detail=f"{gate.gate}: {'passed' if gate.passed else 'failed'}; {gate.message}",
        )
        features.append(feature)
        evidence.append(item)
        linked.append(gate.model_copy(update={"evidence_ids": [item.id]}))
    return schema.model_copy(update={"features": tuple(features), "evidence": tuple(evidence)}), linked


def qualify_trade(symbol: str, df: pd.DataFrame, cfg: dict, scan_date: date) -> TradeAnalysis:
    """Run all qualification gates and return TradeAnalysis."""
    gate_results: list[GateResult] = []

    if df is None or df.empty:
        gate_results.append(
            GateResult(
                gate="pattern_detected",
                gate_type=GateType.MANDATORY,
                passed=False,
                message="no data",
            )
        )
        return _reject(symbol, scan_date, gate_results, None, "no data for symbol")

    scan_ts = pd.Timestamp(scan_date)
    df = df[df.index <= scan_ts]
    if df.empty:
        gate_results.append(
            GateResult(
                gate="pattern_detected",
                gate_type=GateType.MANDATORY,
                passed=False,
                message="no bars on or before scan date",
            )
        )
        return _reject(symbol, scan_date, gate_results, None, "no bars on scan date")

    pattern, policy = _qualification_pattern(df, cfg, scan_date)
    gate_results.append(
        GateResult(
            gate="pattern_detected",
            gate_type=_gate_type(cfg, "pattern_detected"),
            passed=pattern is not None,
            value=pattern.pattern if pattern else None,
            message="pattern detected" if pattern else "no recognizable pattern",
        )
    )
    if pattern is None:
        latest = df.iloc[-1]
        observation_date = df.index[-1]
        timestamp = datetime.combine(scan_date, time.max, tzinfo=timezone.utc)
        feature = Feature(name="pattern_detected", value=False)
        evidence = Evidence(
            feature_id=feature.id,
            source=policy,
            detail="no recognizable baseline pattern at the completed as-of bar",
            status=EvidenceStatus.CONFIRMED,
        )
        no_pattern = PatternSchema(
            observation=Observation(
                pattern="no_pattern",
                direction=Direction.NEUTRAL,
                strength=0.0,
                candle_index=len(df) - 1,
                entry_reference=float(latest["close"]),
                stop_reference=float(latest["close"]),
                feature_ids=(feature.id,),
                evidence_ids=(evidence.id,),
                source_bar_keys=(str(observation_date),),
                source_bar_range=(len(df) - 1, len(df) - 1),
                status=PatternStatus.REJECTED,
                reasons=(Reason(code=ReasonCode.OTHER, message="no recognizable pattern", field="pattern"),),
            ),
            features=(feature,),
            evidence=(evidence,),
            provenance=Provenance(
                source=policy,
                detector_version=policy,
                config_version=str(cfg.get("version", "1.0.0")),
                observed_at=timestamp,
                available_at=timestamp,
            ),
        )
        no_pattern, gate_results = _attach_gate_evidence(no_pattern, gate_results)
        return _reject(
            symbol, scan_date, gate_results, None, "no recognizable pattern",
            pattern_observation=no_pattern,
        )

    scan_timestamp = datetime.combine(scan_date, time.max, tzinfo=timezone.utc)
    bar_count = 3 if pattern.pattern in {"morning_star", "evening_star"} else 2 if pattern.pattern in {
        "bullish_engulfing", "bearish_engulfing", "bullish_harami", "bearish_harami",
        "piercing_pattern", "dark_cloud_cover",
    } else 1
    source_keys = tuple(str(value) for value in df.index[-min(bar_count, len(df)):])
    baseline_schema = from_pattern_result(
        pattern,
        source=policy,
        strategy_version=str(cfg.get("version", "1.0.0")),
        data_timestamp=scan_timestamp,
        observed_at=scan_timestamp,
        available_at=scan_timestamp,
        detector_version=policy,
        config_version=str(cfg.get("version", "1.0.0")),
        source_bar_keys=source_keys,
        source_bar_range=(max(0, len(df) - len(source_keys)), len(df) - 1),
        candle_index=len(df) - 1,
    )

    prior_trend = detect_prior_trend(df)
    pattern_cfg = cfg.get("patterns", {}).get(pattern.pattern, {})
    trend_ok = _prior_trend_ok(pattern.pattern, pattern_cfg, prior_trend, cfg)
    gate_results.append(
        GateResult(
            gate="prior_trend",
            gate_type=_gate_type(cfg, "prior_trend"),
            passed=trend_ok,
            value=prior_trend,
            threshold=pattern_cfg.get("prior_trend"),
            message="prior trend valid" if trend_ok else f"prior trend {prior_trend} invalid",
        )
    )

    vol_cfg = cfg.get("volume", {})
    vol_period = vol_cfg.get("average_period", 10)
    vol_min = vol_cfg.get("minimum_ratio", 1.0)
    volume_available = "volume" in df.columns and len(df) >= 2
    try:
        vol_ratio_value = volume_ratio(df, vol_period) if volume_available else float("nan")
    except (TypeError, ValueError, KeyError):
        vol_ratio_value = float("nan")
    vol_ratio = vol_ratio_value if math.isfinite(vol_ratio_value) else None
    vol_ok = vol_ratio is not None and vol_ratio >= vol_min
    previous_pattern_ratio = None
    if vol_cfg.get("confirm_both_pattern_days") and len(df) >= 2:
        if "volume" in df.columns:
            try:
                prev_avg = float(df["volume"].iloc[-(vol_period + 1) : -1].mean())
                pattern_day_volume = float(df["volume"].iloc[-2])
                if math.isfinite(prev_avg) and math.isfinite(pattern_day_volume) and prev_avg > 0:
                    previous_pattern_ratio = pattern_day_volume / prev_avg
            except (TypeError, ValueError):
                previous_pattern_ratio = None
        vol_ok = vol_ok and previous_pattern_ratio is not None and previous_pattern_ratio >= vol_min
    volume_value = {
        "latest_ratio": round(vol_ratio, 3) if vol_ratio is not None else None,
        "previous_pattern_day_ratio": (
            round(previous_pattern_ratio, 3) if previous_pattern_ratio is not None else None
        ),
    }
    failed_volume_days = []
    if vol_ratio is None:
        failed_volume_days.append("latest ratio unavailable")
    elif vol_ratio < vol_min:
        failed_volume_days.append(f"latest day {vol_ratio:.2f}x")
    if previous_pattern_ratio is not None and previous_pattern_ratio < vol_min:
        failed_volume_days.append(f"previous pattern day {previous_pattern_ratio:.2f}x")
    elif vol_cfg.get("confirm_both_pattern_days") and previous_pattern_ratio is None:
        failed_volume_days.append("previous pattern day ratio unavailable")
    volume_message = (
        "volume confirmed" if vol_ok else
        f"volume insufficient ({', '.join(failed_volume_days)}; minimum {vol_min:.2f}x)"
    )
    gate_results.append(
        GateResult(
            gate="volume_confirmed",
            gate_type=_gate_type(cfg, "volume_confirmed"),
            passed=vol_ok,
            value=volume_value,
            threshold=vol_min,
            message=volume_message,
        )
    )

    sr_bars = cfg.get("timeframe", {}).get("sr_lookback_months", 24) * 21
    sr = find_support_resistance_zones(df, sr_bars)
    support = sr["nearest_support"]
    resistance = sr["nearest_resistance"]
    sr_exists = support is not None or resistance is not None
    gate_results.append(
        GateResult(
            gate="support_resistance_exists",
            gate_type=_gate_type(cfg, "support_resistance_exists"),
            passed=sr_exists,
            value={"support": support, "resistance": resistance},
            message="S/R levels found" if sr_exists else "no S/R levels",
        )
    )

    stop = pattern.stop_reference
    max_sr_dist = cfg.get("support_resistance", {}).get("max_stop_distance_pct", 4.0)
    if pattern.direction == Direction.LONG:
        zone = _zone_for_level(sr["support_zones"], support)
    elif pattern.direction == Direction.SHORT:
        zone = _zone_for_level(sr["resistance_zones"], resistance)
    else:
        zone = None
    aligned = zone is not None and stop_aligned(stop, zone, max_sr_dist)
    sr_distance = None
    if zone is not None:
        low, high = zone
        if stop < low:
            sr_distance = (low - stop) / stop * 100.0 if stop else None
        elif stop > high:
            sr_distance = (stop - high) / stop * 100.0 if stop else None
        else:
            sr_distance = 0.0
    gate_results.append(
        GateResult(
            gate="stop_aligned_with_sr",
            gate_type=_gate_type(cfg, "stop_aligned_with_sr"),
            passed=aligned,
            value=sr_distance,
            threshold=max_sr_dist,
            message="stop aligned with S/R" if aligned else "stop not aligned with S/R",
        )
    )

    dow_evidence = detect_dow_patterns(df)
    dow_ok = len(dow_evidence) > 0
    gate_results.append(
        GateResult(
            gate="dow_pattern",
            gate_type=_gate_type(cfg, "dow_pattern"),
            passed=dow_ok,
            value=dow_evidence,
            message=f"dow evidence: {', '.join(dow_evidence)}" if dow_evidence else "no dow evidence",
        )
    )

    entry = pattern.entry_reference
    min_rr = cfg.get("risk_reward", {}).get("minimum", 1.5)
    target = calc_target_from_sr(entry, stop, pattern.direction, support, resistance, min_rr)
    rr = calc_rr(entry, stop, target, pattern.direction) if target is not None else 0.0
    rr_ok = target is not None and rr >= min_rr
    gate_results.append(
        GateResult(
            gate="risk_reward_minimum",
            gate_type=_gate_type(cfg, "risk_reward_minimum"),
            passed=rr_ok,
            value=round(rr, 3) if target else None,
            threshold=min_rr,
            message=f"R:R {rr:.2f}" if rr_ok else f"R:R {rr:.2f} below {min_rr}",
        )
    )

    ind_cfg = cfg.get("indicators", {})
    rsi_series = compute_rsi(df["close"], ind_cfg.get("rsi", {}).get("period", 14))
    rsi_val = float(rsi_series.iloc[-1]) if not rsi_series.empty and pd.notna(rsi_series.iloc[-1]) else None

    macd_df = compute_macd(
        df["close"],
        fast=ind_cfg.get("macd", {}).get("fast", 12),
        slow=ind_cfg.get("macd", {}).get("slow", 26),
        signal=ind_cfg.get("macd", {}).get("signal", 9),
    )
    macd_label = macd_signal(macd_df)
    rsi_ok = _rsi_confirms(pattern.direction, rsi_val)
    macd_ok = _macd_confirms(pattern.direction, macd_label)

    gate_results.append(
        GateResult(
            gate="macd_confirms",
            gate_type=_gate_type(cfg, "macd_confirms"),
            passed=macd_ok,
            value=macd_label,
            message="MACD confirms" if macd_ok else "MACD does not confirm",
        )
    )
    gate_results.append(
        GateResult(
            gate="rsi_confirms",
            gate_type=_gate_type(cfg, "rsi_confirms"),
            passed=rsi_ok,
            value=rsi_val,
            message="RSI confirms" if rsi_ok else "RSI does not confirm",
        )
    )

    failed = _first_failed_mandatory(gate_results)
    pattern_observation, gate_results = _attach_gate_evidence(baseline_schema, gate_results)
    if failed:
        return _reject(
            symbol, scan_date, gate_results, pattern, failed.message, failed.gate,
            pattern_observation=pattern_observation,
        )

    return TradeAnalysis(
        symbol=symbol,
        scan_date=scan_date,
        decision=Decision.TRADE,
        pattern=pattern,
        gate_results=gate_results,
        trade_plan=None,
        rejection=None,
        pattern_observation_id=pattern_observation.observation.id,
        pattern_observation=pattern_observation.model_dump(mode="json"),
    )


def _reject(
    symbol: str,
    scan_date: date,
    gate_results: list[GateResult],
    pattern,
    message: str,
    failed_gate: str = "pattern_detected",
    pattern_observation: PatternSchema | None = None,
) -> TradeAnalysis:
    return TradeAnalysis(
        symbol=symbol,
        scan_date=scan_date,
        decision=Decision.NO_TRADE,
        pattern=pattern,
        gate_results=gate_results,
        rejection=RejectionReason(
            symbol=symbol,
            pattern=pattern.pattern if pattern else None,
            failed_gate=failed_gate,
            message=message,
            gate_results=gate_results,
        ),
        pattern_observation_id=pattern_observation.observation.id if pattern_observation else None,
        pattern_observation=pattern_observation.model_dump(mode="json") if pattern_observation else None,
    )
