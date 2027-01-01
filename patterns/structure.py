"""Experimental causal swing and trend-structure observations.

The detector is observation-only. It emits confirmed 2+2 pivots and the latest
structure state; callers must not treat these records as active trade signals.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timezone

import pandas as pd

from patterns.asof import prepare_as_of_bars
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
)
from models.trade import Direction


STRUCTURE_VERSION = "structure-2x2-v1"
STRUCTURE_ENABLED_FOR_QUALIFICATION = False


@dataclass(frozen=True)
class Pivot:
    kind: str
    index: int
    anchor: date
    available: date
    price: float
    status: EvidenceStatus = EvidenceStatus.CONFIRMED


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _session_end(day: date) -> datetime:
    return datetime.combine(day, time.max, tzinfo=timezone.utc)


def _record(
    pattern: str,
    *,
    direction: Direction,
    value_name: str,
    value: float | str,
    anchor_index: int,
    available_index: int,
    frame: pd.DataFrame,
    detector_version: str = STRUCTURE_VERSION,
) -> PatternSchema:
    anchor = frame.index[anchor_index]
    available = frame.index[available_index]
    feature = Feature(name=value_name, value=value)
    evidence = Evidence(
        feature_id=feature.id,
        source=detector_version,
        detail=f"{pattern} at {anchor.isoformat()}; available {available.isoformat()}",
        status=EvidenceStatus.CONFIRMED,
    )
    observation = Observation(
        pattern=pattern,
        direction=direction,
        strength=1.0,
        candle_index=anchor_index,
        entry_reference=float(value) if isinstance(value, (int, float)) else 0.0,
        stop_reference=float(value) if isinstance(value, (int, float)) else 0.0,
        feature_ids=(feature.id,),
        evidence_ids=(evidence.id,),
        source_bar_keys=tuple(frame.index[i].isoformat() for i in range(anchor_index, available_index + 1)),
        source_bar_range=(anchor_index, available_index),
        status=PatternStatus.OBSERVED,
    )
    return PatternSchema(
        observation=observation,
        features=(feature,),
        evidence=(evidence,),
        provenance=Provenance(
            source="experimental_structure_detector",
            detector_version=detector_version,
            observed_at=_midnight(anchor),
            available_at=_session_end(available),
        ),
    )


def _pivot_at(frame: pd.DataFrame, index: int) -> Pivot | None:
    center = frame.iloc[index]
    window = frame.iloc[index - 2:index + 3]
    highs = window["high"].astype(float).tolist()
    lows = window["low"].astype(float).tolist()
    center_high = float(center["high"])
    center_low = float(center["low"])
    tied_high = center_high == max(highs) and highs.count(center_high) > 1
    tied_low = center_low == min(lows) and lows.count(center_low) > 1
    if tied_high or tied_low:
        return None
    is_high = center_high == max(highs) and highs.count(center_high) == 1
    is_low = center_low == min(lows) and lows.count(center_low) == 1
    outside = is_high and is_low
    if outside or (not is_high and not is_low):
        return None
    kind = "swing_high" if is_high else "swing_low"
    price = center_high if is_high else center_low
    day = frame.index[index]
    available = frame.index[index + 2]
    return Pivot(kind, index, day, available, price)


def ambiguous_pivots(bars: pd.DataFrame, *, as_of: date | str) -> tuple[tuple[int, str], ...]:
    """Return tied or outside pivot candidates with their ambiguity reason."""
    frame = prepare_as_of_bars(bars, as_of).bars
    output: list[tuple[int, str]] = []
    for index in range(2, max(2, len(frame) - 2)):
        window = frame.iloc[index - 2:index + 3]
        highs = window["high"].astype(float).tolist()
        lows = window["low"].astype(float).tolist()
        high = float(frame.iloc[index]["high"])
        low = float(frame.iloc[index]["low"])
        is_high_extreme = high == max(highs)
        is_low_extreme = low == min(lows)
        reasons: list[str] = []
        if is_high_extreme and highs.count(high) > 1:
            reasons.append("tied_swing_high")
        if is_low_extreme and lows.count(low) > 1:
            reasons.append("tied_swing_low")
        unique_high = is_high_extreme and highs.count(high) == 1
        unique_low = is_low_extreme and lows.count(low) == 1
        if unique_high and unique_low:
            reasons.append("outside_bar_both_extrema")
        if reasons:
            output.append((index, "+".join(reasons)))
    return tuple(output)


def confirmed_pivots(bars: pd.DataFrame, *, as_of: date | str) -> tuple[Pivot, ...]:
    """Return unique 2-left/2-right extrema confirmed by ``as_of``."""
    frame = prepare_as_of_bars(bars, as_of).bars
    if len(frame) < 5:
        return ()
    pivots = [_pivot_at(frame, idx) for idx in range(2, len(frame) - 2)]
    return tuple(pivot for pivot in pivots if pivot is not None)


def classify_structure(pivots: tuple[Pivot, ...]) -> tuple[str, str]:
    """Classify from the last two highs and lows using fixed causal rules."""
    highs = [p.price for p in pivots if p.kind == "swing_high"][-2:]
    lows = [p.price for p in pivots if p.kind == "swing_low"][-2:]
    if len(highs) < 2 or len(lows) < 2:
        return "UNKNOWN", "fewer_than_two_confirmed_highs_or_lows"
    higher_highs = highs[-1] > highs[-2]
    higher_lows = lows[-1] > lows[-2]
    lower_highs = highs[-1] < highs[-2]
    lower_lows = lows[-1] < lows[-2]
    if higher_highs and higher_lows:
        return "HH_HL", "both_swing_sequences_rising"
    if lower_highs and lower_lows:
        return "LH_LL", "both_swing_sequences_falling"
    if highs[-1] == highs[-2] and lows[-1] == lows[-2]:
        return "RANGE", "latest_two_highs_and_lows_equal"
    return "TRANSITION", "swing_sequences_do_not_agree"


def detect_structure_observations(bars: pd.DataFrame, *, as_of: date | str) -> tuple[PatternSchema, ...]:
    """Emit confirmed swings, current structure and protected-level breaks.

    Results are stable ordered by availability, anchor, and pattern. Tied or
    outside extrema do not become pivots. Future rows never enter the frame.
    """
    frame = prepare_as_of_bars(bars, as_of).bars
    if frame.empty:
        return ()
    pivots = confirmed_pivots(frame, as_of=frame.index[-1])
    records: list[PatternSchema] = []
    for pivot in pivots:
        direction = Direction.SHORT if pivot.kind == "swing_high" else Direction.LONG
        records.append(
            _record(
                pivot.kind,
                direction=direction,
                value_name=f"{pivot.kind}_price",
                value=pivot.price,
                anchor_index=pivot.index,
                available_index=pivot.index + 2,
                frame=frame,
            )
        )

    for index, reason_text in ambiguous_pivots(frame, as_of=frame.index[-1]):
        anchor = frame.index[index]
        available = frame.index[index + 2]
        reason = Reason(code=ReasonCode.OTHER, message=reason_text, field="pivot")
        feature = Feature(name="pivot_candidate_status", value="ambiguous")
        evidence = Evidence(feature_id=feature.id, source=STRUCTURE_VERSION, detail=reason_text,
                            status=EvidenceStatus.AMBIGUOUS)
        records.append(PatternSchema(
            observation=Observation(
                pattern="ambiguous_pivot_candidate", direction=Direction.NEUTRAL, strength=0.0,
                candle_index=index, entry_reference=float(frame.iloc[index]["close"]),
                stop_reference=float(frame.iloc[index]["close"]), feature_ids=(feature.id,),
                evidence_ids=(evidence.id,),
                source_bar_keys=tuple(frame.index[i].isoformat() for i in range(index - 2, index + 3)),
                source_bar_range=(index - 2, index + 2), status=PatternStatus.INDETERMINATE,
                reasons=(reason,),
            ),
            features=(feature,), evidence=(evidence,),
            provenance=Provenance(source="experimental_structure_detector", detector_version=STRUCTURE_VERSION,
                                  observed_at=_midnight(anchor), available_at=_session_end(available)),
        ))

    label, reason = classify_structure(pivots)
    latest = len(frame) - 1
    state_feature = Feature(name="structure_state", value=label)
    state_evidence = Evidence(
        feature_id=state_feature.id,
        source=STRUCTURE_VERSION,
        detail=reason,
        status=EvidenceStatus.INSUFFICIENT if label == "UNKNOWN" else EvidenceStatus.CONFIRMED,
    )
    state_direction = Direction.LONG if label == "HH_HL" else Direction.SHORT if label == "LH_LL" else Direction.NEUTRAL
    records.append(
        PatternSchema(
            observation=Observation(
                pattern="trend_structure",
                direction=state_direction,
                strength=1.0 if label in {"HH_HL", "LH_LL"} else 0.0,
                candle_index=latest,
                entry_reference=float(frame.iloc[-1]["close"]),
                stop_reference=float(frame.iloc[-1]["close"]),
                feature_ids=(state_feature.id,),
                evidence_ids=(state_evidence.id,),
                source_bar_keys=tuple(frame.index[i].isoformat() for i in range(max(0, latest - 5), latest + 1)),
                source_bar_range=(max(0, latest - 5), latest),
            ),
            features=(state_feature,),
            evidence=(state_evidence,),
            provenance=Provenance(
                source="experimental_structure_detector",
                detector_version=STRUCTURE_VERSION,
                observed_at=_midnight(frame.index[-1]),
                available_at=_session_end(frame.index[-1]),
            ),
        )
    )

    # Compute confirmed pivots once, then replay their availability by index.
    # Re-scanning every prefix was quadratic and made a universe scan impractical.
    for end in range(5, len(frame) + 1):
        partial_pivots = tuple(p for p in pivots if p.index + 2 < end)
        state = classify_structure(partial_pivots)[0]
        previous = float(frame.iloc[end - 2]["close"]) if end >= 2 else float(frame.iloc[end - 1]["close"])
        close = float(frame.iloc[end - 1]["close"])
        if state == "HH_HL":
            protected = [p for p in partial_pivots if p.kind == "swing_low"]
            level = protected[-1].price if protected else None
            pattern = "protected_low_break"
            if level is not None and previous >= level and close < level:
                records.append(_record(pattern, direction=Direction.SHORT, value_name="protected_level", value=level,
                                       anchor_index=end - 1, available_index=end - 1, frame=frame))
        elif state == "LH_LL":
            protected = [p for p in partial_pivots if p.kind == "swing_high"]
            level = protected[-1].price if protected else None
            pattern = "protected_high_break"
            if level is not None and previous <= level and close > level:
                records.append(_record(pattern, direction=Direction.LONG, value_name="protected_level", value=level,
                                       anchor_index=end - 1, available_index=end - 1, frame=frame))

    unique = {record.observation.id: record for record in records}
    return tuple(sorted(unique.values(), key=lambda item: (
        item.provenance.available_at or datetime.min.replace(tzinfo=timezone.utc),
        item.provenance.observed_at or datetime.min.replace(tzinfo=timezone.utc),
        item.observation.pattern,
        item.observation.id,
    )))
