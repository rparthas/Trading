"""Experimental, observation-only BOS, zone and pullback lifecycles."""

from __future__ import annotations

from datetime import date, datetime, time, timezone

import pandas as pd

from models.trade import Direction
from patterns.asof import prepare_as_of_bars
from patterns.schema import (
    Availability,
    Evidence,
    EvidenceStatus,
    Feature,
    Observation,
    PatternSchema,
    PatternStatus,
    Provenance,
    Reason,
    ReasonCode,
)
from patterns.structure import STRUCTURE_VERSION, Pivot, confirmed_pivots


LIFECYCLE_VERSION = "lifecycles-v1"
LIFECYCLES_ENABLED_FOR_QUALIFICATION = False


def _ts(day) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _session_end(day) -> datetime:
    return datetime.combine(day, time.max, tzinfo=timezone.utc)


def _observation(
    name: str,
    direction: Direction,
    frame: pd.DataFrame,
    *,
    anchor_index: int,
    available_index: int,
    features: tuple[Feature, ...],
    status: EvidenceStatus = EvidenceStatus.CONFIRMED,
    reason: Reason | None = None,
    version: str = LIFECYCLE_VERSION,
) -> PatternSchema:
    evidence = tuple(
        Evidence(
            feature_id=feature.id,
            source=version,
            detail=f"{name}:{feature.name}={feature.value}",
            status=status,
        )
        for feature in features
    )
    anchor = frame.index[anchor_index]
    available = frame.index[available_index]
    numeric = next((float(feature.value) for feature in features if isinstance(feature.value, (int, float))), 0.0)
    observation = Observation(
        pattern=name,
        direction=direction,
        strength=1.0 if status == EvidenceStatus.CONFIRMED else 0.0,
        candle_index=anchor_index,
        entry_reference=numeric,
        stop_reference=numeric,
        feature_ids=tuple(feature.id for feature in features),
        evidence_ids=tuple(item.id for item in evidence),
        source_bar_keys=tuple(frame.index[i].isoformat() for i in range(anchor_index, available_index + 1)),
        source_bar_range=(anchor_index, available_index),
        status=PatternStatus.INDETERMINATE if status in {EvidenceStatus.AMBIGUOUS, EvidenceStatus.INSUFFICIENT, EvidenceStatus.INVALID} else PatternStatus.OBSERVED,
        reasons=(reason,) if reason is not None else (),
    )
    return PatternSchema(
        observation=observation,
        features=features,
        evidence=evidence,
        provenance=Provenance(
            source="experimental_lifecycle_detector",
            detector_version=version,
            observed_at=_ts(anchor),
            available_at=_session_end(available),
            attributes={"qualification_enabled": "false"},
        ),
    )


def _atr(frame: pd.DataFrame, index: int, period: int) -> float | None:
    if index < period:
        return None
    ranges: list[float] = []
    for pos in range(index - period + 1, index + 1):
        row = frame.iloc[pos]
        previous_close = float(frame.iloc[pos - 1]["close"])
        ranges.append(max(
            float(row["high"]) - float(row["low"]),
            abs(float(row["high"]) - previous_close),
            abs(float(row["low"]) - previous_close),
        ))
    return sum(ranges) / period


def _latest_levels(pivots: tuple[Pivot, ...]) -> tuple[Pivot | None, Pivot | None]:
    highs = [pivot for pivot in pivots if pivot.kind == "swing_high"]
    lows = [pivot for pivot in pivots if pivot.kind == "swing_low"]
    return (highs[-1] if highs else None, lows[-1] if lows else None)


def calculate_pullback_depth(
    impulse_start: float, impulse_end: float, current_price: float, *, bullish: bool
) -> tuple[float | None, EvidenceStatus, str | None]:
    """Return retracement/impulse and explicit invalid-impulse status."""
    impulse = abs(impulse_end - impulse_start)
    if not all(pd.notna(value) for value in (impulse_start, impulse_end, current_price)) or impulse <= 0:
        return None, EvidenceStatus.INVALID, "impulse range is zero or invalid"
    retracement = impulse_end - current_price if bullish else current_price - impulse_end
    if retracement <= 0:
        return None, EvidenceStatus.INSUFFICIENT, "no completed retracement is present"
    depth = retracement / impulse
    if depth > 1:
        return depth, EvidenceStatus.INVALID, "retracement exceeds impulse range"
    return depth, EvidenceStatus.CONFIRMED, None


def detect_lifecycle_observations(
    bars: pd.DataFrame,
    *,
    as_of: date | str,
    zone_tolerance_atr: float = 0.5,
    atr_period: int = 14,
) -> tuple[PatternSchema, ...]:
    """Emit completed-bar structure lifecycles known at ``as_of`` only."""
    if zone_tolerance_atr <= 0 or atr_period < 1:
        raise ValueError("zone tolerance and ATR period must be positive")
    frame = prepare_as_of_bars(bars, as_of).bars
    if frame.empty:
        return ()
    latest = len(frame) - 1
    pivots = confirmed_pivots(frame, as_of=frame.index[-1])
    high_pivot, low_pivot = _latest_levels(pivots)
    records: list[PatternSchema] = []
    row = frame.iloc[-1]
    close = float(row["close"])
    open_price = float(row["open"])
    high = float(row["high"])
    low = float(row["low"])

    # A candidate level comes from a confirmed wick pivot. Only a completed
    # close beyond it confirms BOS; a wick-only crossing remains evidence.
    outside_range = (
        high_pivot is not None and low_pivot is not None
        and high > high_pivot.price and low < low_pivot.price
    )
    if outside_range:
        records.append(_observation(
            "ambiguous_range_break", Direction.NEUTRAL, frame,
            anchor_index=latest, available_index=latest,
            features=(Feature(name="range_lower", value=low_pivot.price),
                      Feature(name="range_upper", value=high_pivot.price),
                      Feature(name="bar_high", value=high), Feature(name="bar_low", value=low)),
            status=EvidenceStatus.AMBIGUOUS,
            reason=Reason(code=ReasonCode.OTHER, message="daily OHLC crossed both range boundaries; sequence unknown", field="ohlc"),
        ))
    if not outside_range and high_pivot is not None and high > high_pivot.price:
        confirmed = close > high_pivot.price
        gap = open_price > high_pivot.price
        name = "bos_up" if confirmed else "wick_only_up"
        status = EvidenceStatus.CONFIRMED if confirmed else EvidenceStatus.AMBIGUOUS
        reason = None if confirmed else Reason(code=ReasonCode.OTHER, message="wick crossed; close did not confirm", field="close")
        records.append(_observation(
            name, Direction.LONG if confirmed else Direction.NEUTRAL, frame,
            anchor_index=latest, available_index=latest,
            features=(Feature(name="candidate_level", value=high_pivot.price),
                      Feature(name="completed_close", value=close), Feature(name="gap_open", value=gap)),
            status=status, reason=reason,
        ))
    if not outside_range and low_pivot is not None and low < low_pivot.price:
        confirmed = close < low_pivot.price
        gap = open_price < low_pivot.price
        name = "bos_down" if confirmed else "wick_only_down"
        status = EvidenceStatus.CONFIRMED if confirmed else EvidenceStatus.AMBIGUOUS
        reason = None if confirmed else Reason(code=ReasonCode.OTHER, message="wick crossed; close did not confirm", field="close")
        records.append(_observation(
            name, Direction.SHORT if confirmed else Direction.NEUTRAL, frame,
            anchor_index=latest, available_index=latest,
            features=(Feature(name="candidate_level", value=low_pivot.price),
                      Feature(name="completed_close", value=close), Feature(name="gap_open", value=gap)),
            status=status, reason=reason,
        ))

    # ATR and constituent pivots are both available by the current completed bar.
    atr = _atr(frame, latest, atr_period)
    if atr is not None:
        tolerance = zone_tolerance_atr * atr
        candidates = [pivot for pivot in pivots if latest - pivot.index <= max(atr_period, 20)]
        clusters: list[list[Pivot]] = []
        for pivot in candidates:
            matching = next((group for group in clusters if any(abs(pivot.price - member.price) <= tolerance for member in group)), None)
            if matching is None:
                clusters.append([pivot])
            else:
                matching.append(pivot)
        for cluster in clusters:
            prices = [pivot.price for pivot in cluster]
            center = sum(prices) / len(prices)
            lo, hi = center - tolerance, center + tolerance
            direction = Direction.LONG if all(p.kind == "swing_low" for p in cluster) else Direction.SHORT if all(p.kind == "swing_high" for p in cluster) else Direction.NEUTRAL
            first_index = min(p.index for p in cluster)
            records.append(_observation(
                "support_resistance_zone", direction, frame,
                anchor_index=first_index, available_index=latest,
                features=(Feature(name="zone_lower", value=lo), Feature(name="zone_upper", value=hi),
                          Feature(name="zone_tolerance", value=tolerance),
                          Feature(name="constituent_pivots", value=",".join(f"{p.kind}@{p.anchor.isoformat()}" for p in cluster)),
                          Feature(name="atr_period", value=atr_period),
                          Feature(name="zone_tolerance_atr", value=zone_tolerance_atr)),
            ))

    # Pullback depth uses the latest valid low-to-high impulse (or high-to-low).
    ordered = sorted(pivots, key=lambda p: p.index)
    bullish_pairs = [(a, b) for a, b in zip(ordered, ordered[1:]) if a.kind == "swing_low" and b.kind == "swing_high"]
    bearish_pairs = [(a, b) for a, b in zip(ordered, ordered[1:]) if a.kind == "swing_high" and b.kind == "swing_low"]
    pair = bullish_pairs[-1] if bullish_pairs and (not bearish_pairs or bullish_pairs[-1][1].index > bearish_pairs[-1][1].index) else bearish_pairs[-1] if bearish_pairs else None
    if pair is not None:
        start, end = pair
        impulse = abs(end.price - start.price)
        if end.index < latest:
            retraced = end.price - low if start.kind == "swing_low" else high - end.price
            depth, status, status_message = calculate_pullback_depth(
                start.price,
                end.price,
                low if start.kind == "swing_low" else high,
                bullish=start.kind == "swing_low",
            )
            if depth is not None:
                reason = Reason(code=ReasonCode.INVALID, message=status_message, field="pullback_depth") if status == EvidenceStatus.INVALID else None
                records.append(_observation(
                    "pullback_depth", Direction.LONG if start.kind == "swing_low" else Direction.SHORT, frame,
                    anchor_index=end.index, available_index=latest,
                    features=(Feature(name="impulse_start", value=start.price), Feature(name="impulse_end", value=end.price),
                              Feature(name="impulse_range", value=impulse), Feature(name="retracement", value=retraced),
                              Feature(name="pullback_depth", value=depth)),
                    status=status,
                    reason=reason,
                ))

    # False-break lifecycle: a close outside the last confirmed range followed
    # by a close back inside within the next two completed sessions.
    if high_pivot is not None and low_pivot is not None and high_pivot.price > low_pivot.price:
        upper, lower = high_pivot.price, low_pivot.price
        for breakout_index in range(4, latest):
            known_pivots = confirmed_pivots(frame.iloc[:breakout_index + 1], as_of=frame.index[breakout_index])
            known_high, known_low = _latest_levels(known_pivots)
            if known_high is None or known_low is None or known_high.price <= known_low.price:
                continue
            breakout_upper, breakout_lower = known_high.price, known_low.price
            breakout_close = float(frame.iloc[breakout_index]["close"])
            side = "up" if breakout_close > breakout_upper else "down" if breakout_close < breakout_lower else None
            if side is None:
                continue
            for reentry_index in range(breakout_index + 1, min(breakout_index + 3, latest + 1)):
                reentry_close = float(frame.iloc[reentry_index]["close"])
                if breakout_lower < reentry_close < breakout_upper:
                    records.append(_observation(
                        f"false_break_{side}", Direction.NEUTRAL, frame,
                        anchor_index=breakout_index, available_index=reentry_index,
                        features=(Feature(name="range_lower", value=breakout_lower), Feature(name="range_upper", value=breakout_upper),
                                  Feature(name="breakout_close", value=breakout_close),
                                  Feature(name="reentry_close", value=reentry_close),
                                  Feature(name="sessions_to_reentry", value=reentry_index - breakout_index)),
                    ))
                    break

    unique = {item.observation.id: item for item in records}
    return tuple(sorted(unique.values(), key=lambda item: (
        item.provenance.available_at or datetime.min.replace(tzinfo=timezone.utc),
        item.provenance.observed_at or datetime.min.replace(tzinfo=timezone.utc),
        item.observation.pattern,
        item.observation.id,
    )))
