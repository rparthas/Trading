from datetime import timedelta

import pandas as pd

from models.trade import Direction
from patterns.lifecycles import calculate_pullback_depth, detect_lifecycle_observations
from patterns.registry import qualification_enabled


def _bars(highs, lows, opens=None, closes=None):
    opens = opens or [(h + l) / 2 for h, l in zip(highs, lows)]
    closes = closes or opens
    dates = pd.bdate_range("2026-01-01", periods=len(highs))
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows, "close": closes, "volume": [1000] * len(highs)},
        index=dates,
    )


def _find(records, pattern):
    return [record for record in records if record.observation.pattern == pattern]


def test_wick_only_move_does_not_confirm_bos_and_gap_close_does():
    wick = _bars([10, 12, 15, 13, 12, 17], [8, 9, 10, 9, 8, 12],
                 [9, 11, 14, 12, 11, 16], [9, 11, 14, 12, 11, 14])
    records = detect_lifecycle_observations(wick, as_of=wick.index[-1].date())
    candidate = _find(records, "wick_only_up")[0]
    assert candidate.evidence[0].status.value == "ambiguous"
    assert candidate.observation.direction == Direction.NEUTRAL
    assert not _find(records, "bos_up")

    gap = wick.astype(float).copy()
    gap.iloc[-1] = [16, 17, 15.5, 16.5, 1000]
    records = detect_lifecycle_observations(gap, as_of=gap.index[-1].date())
    bos = _find(records, "bos_up")[0]
    assert bos.observation.direction == Direction.LONG
    assert next(feature for feature in bos.features if feature.name == "gap_open").value is True


def test_false_break_requires_reentry_within_two_completed_sessions():
    bars = _bars(
        [10, 12, 15, 13, 12, 14, 13, 17, 14],
        [8, 9, 10, 9, 7, 9, 10, 12, 10],
        closes=[9, 11, 14, 12, 8, 13, 12, 16, 12],
    )
    records = detect_lifecycle_observations(bars, as_of=bars.index[-1].date())
    false_break = _find(records, "false_break_up")
    assert len(false_break) == 1
    assert false_break[0].observation.direction == Direction.NEUTRAL
    assert next(feature for feature in false_break[0].features if feature.name == "sessions_to_reentry").value == 1


def test_pullback_depth_and_future_invariance():
    bars = _bars(
        [10, 12, 15, 13, 12, 14, 17, 15, 14],
        [8, 9, 10, 9, 7, 9, 11, 12, 10],
        closes=[9, 11, 14, 12, 8, 13, 16, 14, 11],
    )
    decision = bars.index[-1].date()
    records = detect_lifecycle_observations(bars, as_of=decision)
    pullback = _find(records, "pullback_depth")[0]
    depth = next(feature.value for feature in pullback.features if feature.name == "pullback_depth")
    assert 0 < depth < 1

    future = _bars([50], [40]).set_axis([bars.index[-1] + timedelta(days=1)])
    appended = pd.concat([bars, future])
    assert detect_lifecycle_observations(appended, as_of=decision) == records


def test_zero_and_overrun_impulses_are_invalid_evidence():
    depth, status, reason = calculate_pullback_depth(10.0, 10.0, 9.0, bullish=True)
    assert depth is None and status.value == "invalid" and reason
    depth, status, reason = calculate_pullback_depth(8.0, 17.0, 6.0, bullish=True)
    assert depth > 1 and status.value == "invalid" and reason == "retracement exceeds impulse range"


def test_zones_have_pivot_provenance_and_versioned_parameters():
    highs = [10, 12, 15, 13, 12, 14, 13, 12, 14, 13, 12, 14, 13, 12, 14, 13, 12]
    lows = [8, 9, 10, 9, 8, 9, 10, 9, 8, 9, 10, 9, 8, 9, 10, 9, 8]
    bars = _bars(highs, lows)
    records = detect_lifecycle_observations(bars, as_of=bars.index[-1].date(), zone_tolerance_atr=0.5, atr_period=14)
    zones = _find(records, "support_resistance_zone")
    assert zones
    zone = zones[0]
    constituent = next(feature for feature in zone.features if feature.name == "constituent_pivots")
    assert "swing_" in constituent.value
    assert zone.provenance.available_at.date() == bars.index[-1].date()
    assert zone.provenance.attributes == {"qualification_enabled": "false"}
    assert not qualification_enabled("bos_zones_pullbacks")


def test_outside_range_bar_is_explicitly_ambiguous():
    bars = _bars(
        [10, 12, 15, 13, 12, 14, 13, 18],
        [8, 9, 10, 9, 7, 9, 10, 6],
        closes=[9, 11, 14, 12, 8, 13, 12, 12],
    )
    records = detect_lifecycle_observations(bars, as_of=bars.index[-1].date())
    ambiguous = _find(records, "ambiguous_range_break")
    assert len(ambiguous) == 1
    assert ambiguous[0].evidence[0].status.value == "ambiguous"
    assert not _find(records, "bos_up")
    assert not _find(records, "bos_down")
