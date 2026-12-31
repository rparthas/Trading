from datetime import date, timedelta

import pandas as pd

from models.trade import Direction
from patterns.registry import qualification_enabled
from patterns.structure import Pivot, ambiguous_pivots, classify_structure, confirmed_pivots, detect_structure_observations


def _bars(highs, lows=None, closes=None):
    lows = lows or [high - 2 for high in highs]
    closes = closes or [(high + low) / 2 for high, low in zip(highs, lows)]
    dates = pd.bdate_range("2026-01-01", periods=len(highs))
    return pd.DataFrame(
        {"open": closes, "high": highs, "low": lows, "close": closes, "volume": [100] * len(highs)},
        index=dates,
    )


def test_two_left_two_right_pivot_availability_and_warmup():
    bars = _bars([10, 11, 15, 12, 10], [8, 9, 10, 9, 8])
    assert confirmed_pivots(bars, as_of=bars.index[3].date()) == ()
    pivots = confirmed_pivots(bars, as_of=bars.index[4].date())
    assert len(pivots) == 1
    assert pivots[0].kind == "swing_high"
    assert pivots[0].anchor == bars.index[2].date()
    assert pivots[0].available == bars.index[4].date()
    assert confirmed_pivots(bars.iloc[:4], as_of=bars.index[3].date()) == ()


def test_tied_and_outside_extrema_are_not_confirmed():
    tied = _bars([10, 11, 15, 15, 10], [8, 9, 10, 9, 8])
    tied_with_opposite_extremum = _bars([10, 11, 15, 15, 10], [8, 9, 5, 9, 8])
    outside = _bars([10, 11, 15, 12, 10], [8, 9, 5, 9, 8])
    assert confirmed_pivots(tied, as_of=tied.index[-1].date()) == ()
    assert confirmed_pivots(tied_with_opposite_extremum, as_of=tied_with_opposite_extremum.index[-1].date()) == ()
    assert confirmed_pivots(outside, as_of=outside.index[-1].date()) == ()
    assert ambiguous_pivots(tied, as_of=tied.index[-1].date())
    outside_records = detect_structure_observations(outside, as_of=outside.index[-1].date())
    ambiguous = [record for record in outside_records if record.observation.pattern == "ambiguous_pivot_candidate"]
    assert len(ambiguous) == 1
    assert ambiguous[0].evidence[0].status.value == "ambiguous"


def test_structure_state_rules_cover_up_down_range_transition_and_unknown():
    p = lambda kind, value: Pivot(kind, 0, date(2026, 1, 1), date(2026, 1, 3), value)
    assert classify_structure((p("swing_high", 10), p("swing_high", 12), p("swing_low", 5), p("swing_low", 7)))[0] == "HH_HL"
    assert classify_structure((p("swing_high", 12), p("swing_high", 10), p("swing_low", 7), p("swing_low", 5)))[0] == "LH_LL"
    assert classify_structure((p("swing_high", 10), p("swing_high", 10), p("swing_low", 5), p("swing_low", 5)))[0] == "RANGE"
    assert classify_structure((p("swing_high", 10), p("swing_high", 12), p("swing_low", 7), p("swing_low", 5)))[0] == "TRANSITION"
    assert classify_structure((p("swing_high", 10), p("swing_low", 5)))[0] == "UNKNOWN"


def test_observations_are_future_invariant_and_disabled_for_qualification():
    bars = _bars([10, 11, 15, 12, 10, 11, 14, 12, 10])
    decision = bars.index[6].date()
    changed = pd.concat([bars, _bars([99]).set_axis([bars.index[-1] + timedelta(days=1)])])
    before = detect_structure_observations(bars, as_of=decision)
    after = detect_structure_observations(changed, as_of=decision)
    assert before == after
    assert detect_structure_observations(bars.copy(), as_of=decision) == before
    assert not qualification_enabled("market_structure")
    assert not qualification_enabled("bos_zones_pullbacks")
    assert all(record.provenance.available_at >= record.provenance.observed_at for record in before)


def test_duplicate_structure_observations_are_suppressed():
    bars = _bars([10, 11, 15, 12, 10, 11, 14, 12, 10])
    observations = detect_structure_observations(bars, as_of=bars.index[-1].date())
    ids = [record.observation.id for record in observations]
    assert len(ids) == len(set(ids))


def test_protected_level_break_requires_completed_close_crossing():
    highs = [10, 12, 15, 13, 12, 14, 17, 15, 14, 14.5, 15, 14]
    lows = [7, 8, 9, 10, 8, 10, 11, 12, 10, 12, 11, 9]
    closes = [9, 11, 14, 12, 9, 13, 16, 14, 11, 13, 12, 9.5]
    bars = _bars(highs, lows, closes)
    observations = detect_structure_observations(bars, as_of=bars.index[-1].date())
    breaks = [record for record in observations if record.observation.pattern == "protected_low_break"]
    assert len(breaks) == 1
    assert breaks[0].observation.direction == Direction.SHORT
    assert breaks[0].features[0].value == 10.0
    assert breaks[0].provenance.available_at.date() == bars.index[-1].date()
