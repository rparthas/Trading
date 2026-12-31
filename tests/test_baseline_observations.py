from copy import deepcopy

import pandas as pd
import pytest

from config import load_strategy
from patterns.baseline_observations import (
    detect_baseline_observations,
    detect_best_baseline_observation,
)
from patterns.detect import detect_best_pattern
from patterns.schema import PatternSchema


def _downtrend(last, prior=()):
    rows = [
        {"open": 120 - i, "high": 121 - i, "low": 115 - i, "close": 116 - i, "volume": 1000}
        for i in range(18)
    ]
    return pd.DataFrame(rows + list(prior) + [last])


def _shape(result):
    if result is None:
        return None
    item = result.observation if isinstance(result, PatternSchema) else result
    return (item.pattern, item.direction, item.strength, item.entry_reference, item.stop_reference)


@pytest.mark.parametrize("last", [
    {"open": 101, "high": 111, "low": 101, "close": 111, "volume": 1200},
    {"open": 102, "high": 103, "low": 95, "close": 102.5, "volume": 1200},
    {"open": 100, "high": 101, "low": 99, "close": 100.01, "volume": 1200},
    {"open": 101, "high": 103, "low": 99, "close": 101, "volume": 1000},
])
def test_single_observation_selector_matches_legacy(last):
    cfg = load_strategy()
    bars = _downtrend(last)
    typed = detect_best_baseline_observation(bars, cfg)
    legacy = detect_best_pattern(bars, cfg)
    assert _shape(typed) == _shape(legacy)
    assert (typed.to_pattern_result() if typed else None) == legacy


def test_multi_overlap_is_retained_and_selector_matches_legacy():
    cfg = load_strategy()
    prior = {"open": 102., "high": 103., "low": 98., "close": 99., "volume": 1000}
    # Equal body bounds make both inclusive engulfing and harami predicates true.
    latest = {"open": 99., "high": 104., "low": 98., "close": 102., "volume": 2000}
    bars = _downtrend(latest, [prior])
    observations = detect_baseline_observations(bars, cfg)
    names = {item.observation.pattern for item in observations}
    assert {"bullish_engulfing", "bullish_harami"}.issubset(names)
    assert all(item.observation.source_bar_range == (len(bars) - 2, len(bars) - 1)
               for item in observations if item.observation.pattern in {"bullish_engulfing", "bullish_harami"})
    typed = detect_best_baseline_observation(bars, cfg)
    legacy = detect_best_pattern(bars, cfg)
    assert _shape(typed) == _shape(legacy)
    assert typed.to_pattern_result() == legacy


def test_neutral_observations_are_kept_but_standalone_selection_is_none():
    cfg = load_strategy()
    bars = pd.DataFrame([{"open": 100., "high": 101., "low": 99., "close": 100.01, "volume": 1000}])
    records = detect_baseline_observations(bars, cfg)
    assert "doji" in {item.observation.pattern for item in records}
    assert all(item.observation.source_bar_range == (0, 0) for item in records)
    assert detect_best_baseline_observation(bars, cfg) is None


def test_as_of_excludes_future_and_is_deterministic():
    cfg = load_strategy()
    bars = _downtrend({"open": 102., "high": 103., "low": 95., "close": 102.5, "volume": 1200})
    bars.index = pd.bdate_range("2026-01-01", periods=len(bars))
    future = pd.DataFrame([{"open": 100, "high": 110, "low": 99, "close": 109, "volume": 1}], index=[pd.Timestamp("2027-01-01")])
    full = pd.concat([bars, future])
    first = detect_baseline_observations(full, cfg, as_of=bars.index[-1].date())
    second = detect_baseline_observations(full.copy(), cfg, as_of=bars.index[-1].date())
    assert first == second
    assert all(item.provenance.available_at.date() == bars.index[-1].date() for item in first)
    assert detect_best_baseline_observation(full, cfg, as_of=bars.index[-1].date()) is not None


def test_new_adapter_is_disabled_for_qualification():
    from patterns.baseline_observations import BASELINE_OBSERVATIONS_ENABLED_FOR_QUALIFICATION

    assert BASELINE_OBSERVATIONS_ENABLED_FOR_QUALIFICATION is False
