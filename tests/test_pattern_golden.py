"""Golden checks for the current configured detector and qualification behavior."""

from copy import deepcopy
from datetime import date

import pandas as pd
import pytest

from config import load_strategy
from models.trade import Decision, Direction
from patterns.detect import detect_best_pattern
from patterns.multi_candle import detect_multi_patterns
from patterns.single_candle import detect_single_patterns
from strategy.qualification import qualify_trade


def _downtrend(last: dict, prior: list[dict] | None = None) -> pd.DataFrame:
    rows = [
        {"open": 120 - i, "high": 121 - i, "low": 115 - i, "close": 116 - i, "volume": 1000}
        for i in range(18)
    ]
    return pd.DataFrame(rows + (prior or []) + [last])


def _shape(result):
    if result is None:
        return None
    return {
        "pattern": result.pattern,
        "direction": result.direction.value,
        "strength": result.strength,
        "entry": result.entry_reference,
        "stop": result.stop_reference,
    }


def _uptrend(last: dict, prior: list[dict] | None = None) -> pd.DataFrame:
    rows = [
        {"open": 80 + i, "high": 82 + i, "low": 79 + i, "close": 81 + i, "volume": 1000}
        for i in range(18)
    ]
    return pd.DataFrame(rows + (prior or []) + [last])


@pytest.mark.parametrize(
    ("bars", "expected"),
    [
        ([{"open": 101, "high": 111, "low": 101, "close": 111, "volume": 1200}],
         {"pattern": "bullish_marubozu", "direction": "LONG", "strength": 1.0, "entry": 111.0, "stop": 101.0}),
        ([{"open": 102, "high": 103, "low": 95, "close": 102.5, "volume": 1200}],
         {"pattern": "hammer", "direction": "LONG", "strength": 1.0, "entry": 102.5, "stop": 95.0}),
        ([{"open": 100, "high": 101, "low": 99, "close": 100.01, "volume": 1200}],
         {"pattern": "doji", "direction": "NEUTRAL", "strength": 0.8999999999999488, "entry": 100.01, "stop": 99.0}),
    ],
)
def test_single_candle_golden(bars, expected):
    cfg = load_strategy()
    data = _downtrend(bars[-1])
    assert _shape(detect_single_patterns(data, cfg)) == expected


@pytest.mark.parametrize(
    ("trend", "bar", "pattern", "direction", "entry", "stop"),
    [
        ("down", {"open": 110, "high": 110, "low": 100, "close": 100, "volume": 1200}, "bearish_marubozu", "SHORT", 100.0, 110.0),
        ("up", {"open": 103, "high": 103.2, "low": 95, "close": 102.9, "volume": 1200}, "hanging_man", "SHORT", 102.9, 103.2),
        ("up", {"open": 103, "high": 111, "low": 102.8, "close": 102.9, "volume": 1200}, "shooting_star", "SHORT", 102.9, 111.0),
        ("down", {"open": 100, "high": 103, "low": 98, "close": 101, "volume": 1200}, "spinning_top", "NEUTRAL", 101.0, 98.0),
    ],
)
def test_additional_single_family_golden(trend, bar, pattern, direction, entry, stop):
    cfg = load_strategy()
    data = _downtrend(bar) if trend == "down" else _uptrend(bar)
    result = detect_single_patterns(data, cfg)
    assert result is not None
    assert (result.pattern, result.direction.value, result.entry_reference, result.stop_reference) == (
        pattern, direction, entry, stop
    )


@pytest.mark.parametrize(
    ("trend", "pattern_bars", "expected_pattern", "direction", "strength", "entry", "stop"),
    [
        ("up", [
            {"open": 98., "high": 104., "low": 97., "close": 103., "volume": 1000},
            {"open": 104., "high": 105., "low": 97., "close": 98., "volume": 1000},
        ], "bearish_engulfing", "SHORT", 0.75, 98.0, 105.0),
        ("down", [
            {"open": 103., "high": 104., "low": 97., "close": 98., "volume": 1000},
            {"open": 99., "high": 102., "low": 98., "close": 101., "volume": 1000},
        ], "bullish_harami", "LONG", 0.75, 101.0, 97.0),
        ("up", [
            {"open": 98., "high": 104., "low": 97., "close": 103., "volume": 1000},
            {"open": 102., "high": 103., "low": 99., "close": 100., "volume": 1000},
        ], "bearish_harami", "SHORT", 0.75, 100.0, 104.0),
        ("down", [
            {"open": 103., "high": 104., "low": 97., "close": 98., "volume": 1000},
            {"open": 97., "high": 102., "low": 96., "close": 101.5, "volume": 1000},
        ], "piercing_pattern", "LONG", 0.7, 101.5, 96.0),
        ("up", [
            {"open": 98., "high": 104., "low": 97., "close": 103., "volume": 1000},
            {"open": 104., "high": 105., "low": 99., "close": 99.5, "volume": 1000},
        ], "dark_cloud_cover", "SHORT", 0.7, 99.5, 105.0),
        ("down", [
            {"open": 103., "high": 104., "low": 97.5, "close": 98., "volume": 1000},
            {"open": 96., "high": 97., "low": 95., "close": 96.01, "volume": 1000},
            {"open": 102., "high": 105., "low": 98., "close": 104., "volume": 1000},
        ], "morning_star", "LONG", 0.85, 104.0, 95.0),
        ("up", [
            {"open": 98., "high": 103.5, "low": 97., "close": 103., "volume": 1000},
            {"open": 104., "high": 105., "low": 103.75, "close": 104.01, "volume": 1000},
            {"open": 99., "high": 103., "low": 96., "close": 97., "volume": 1000},
        ], "evening_star", "SHORT", 0.85, 97.0, 105.0),
    ],
)
def test_remaining_multi_family_golden(trend, pattern_bars, expected_pattern, direction, strength, entry, stop):
    cfg = load_strategy()
    base = [
        {"open": 120 - i, "high": 121 - i, "low": 115 - i, "close": 116 - i, "volume": 1000}
        for i in range(18)
    ] if trend == "down" else [
        {"open": 80 + i, "high": 82 + i, "low": 79 + i, "close": 81 + i, "volume": 1000}
        for i in range(18)
    ]
    result = detect_multi_patterns(pd.DataFrame(base + pattern_bars), cfg)
    assert result is not None
    assert (result.pattern, result.direction.value, result.strength, result.entry_reference, result.stop_reference) == (
        expected_pattern, direction, strength, entry, stop
    )


def test_multi_candle_overlap_and_neutral_filter_golden():
    cfg = load_strategy()
    prior = {"open": 102.0, "high": 103.0, "low": 98.0, "close": 99.0, "volume": 1000}
    latest = {"open": 98.5, "high": 104.0, "low": 98.0, "close": 103.5, "volume": 2000}
    data = _downtrend(latest, [prior])
    expected = {"pattern": "bullish_engulfing", "direction": "LONG", "strength": 0.75, "entry": 103.5, "stop": 98.0}
    assert _shape(detect_multi_patterns(data, cfg)) == expected
    assert _shape(detect_best_pattern(data, cfg)) == expected

    doji = pd.DataFrame([{"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.05, "volume": 1000}])
    assert detect_single_patterns(doji, cfg).pattern == "doji"
    assert detect_best_pattern(doji, cfg) is None


def test_qualification_no_pattern_and_rejection_golden():
    cfg = load_strategy()
    no_pattern = pd.DataFrame([{"open": 100, "high": 101, "low": 99, "close": 100, "volume": 1000}], index=[pd.Timestamp("2026-09-18")])
    a = qualify_trade("TEST", no_pattern, cfg, date(2026, 9, 19))
    assert (a.decision, a.pattern, a.rejection.failed_gate) == (Decision.NO_TRADE, None, "pattern_detected")
    assert a.pattern_observation["observation"]["pattern"] == "no_pattern"
    assert a.pattern_observation_id == a.pattern_observation["observation"]["id"]
    assert a.gate_results[0].evidence_ids

    bars = []
    for i in range(60):
        close = 100 - i * 0.5
        bars.append({"open": close + 0.2, "high": close + 0.5, "low": close - 0.5, "close": close, "volume": 1_000_000})
    bars[-1] = {"open": 70.0, "high": 70.2, "low": 67.0, "close": 70.1, "volume": 3_000_000}
    data = pd.DataFrame(bars, index=pd.bdate_range(end="2026-09-19", periods=len(bars)))
    result = qualify_trade("TEST", data, cfg, date(2026, 9, 19))
    assert result.decision == Decision.NO_TRADE
    assert result.pattern is not None and result.pattern.pattern == "hammer"
    assert result.rejection.failed_gate == "support_resistance_exists"


def test_qualification_trade_and_gate_references_golden():
    cfg = load_strategy()
    # Keep pattern and trend as mandatory; the remaining checks are recorded
    # as qualification evidence without making this focused golden depend on
    # indicator or support/resistance calculations.
    cfg = deepcopy(cfg)
    for gate in cfg["gates"].values():
        gate["type"] = "confirmatory"
    cfg["gates"]["pattern_detected"]["type"] = "mandatory"
    cfg["gates"]["prior_trend"]["type"] = "mandatory"

    prior = {"open": 102.0, "high": 103.0, "low": 98.0, "close": 99.0, "volume": 1000}
    latest = {"open": 98.5, "high": 104.0, "low": 98.0, "close": 103.5, "volume": 2000}
    data = _downtrend(latest, [prior])
    data.index = pd.bdate_range(end="2026-09-19", periods=len(data))
    result = qualify_trade("TEST", data, cfg, date(2026, 9, 19))

    assert result.decision == Decision.TRADE
    assert _shape(result.pattern) == {
        "pattern": "bullish_engulfing", "direction": "LONG", "strength": 0.75,
        "entry": 103.5, "stop": 98.0,
    }
    gates = {gate.gate: gate for gate in result.gate_results}
    assert gates["pattern_detected"].passed and gates["pattern_detected"].value == "bullish_engulfing"
    assert gates["prior_trend"].passed and gates["prior_trend"].value == "downtrend"
    assert gates["volume_confirmed"].value["latest_ratio"] > 1.0
    assert result.rejection is None
    assert result.pattern_observation_id == result.pattern_observation["observation"]["id"]
    evidence_ids = {item["id"] for item in result.pattern_observation["evidence"]}
    assert all(gate.evidence_ids and set(gate.evidence_ids).issubset(evidence_ids) for gate in result.gate_results)


def test_golden_families_cover_current_configuration():
    cfg = load_strategy()
    single = {"bullish_marubozu", "bearish_marubozu", "hammer", "hanging_man",
              "shooting_star", "doji", "spinning_top"}
    two_bar = {"bullish_engulfing", "bearish_engulfing", "bullish_harami",
               "bearish_harami", "piercing_pattern", "dark_cloud_cover"}
    three_bar = {"morning_star", "evening_star"}
    assert set(cfg["patterns"]) == single | two_bar | three_bar
    assert single.isdisjoint(two_bar | three_bar)
    assert two_bar.isdisjoint(three_bar)


def test_detector_replay_is_deterministic():
    cfg = load_strategy()
    data = _downtrend({"open": 102, "high": 103, "low": 95, "close": 102.5, "volume": 1200})
    first = _shape(detect_best_pattern(data, cfg))
    assert _shape(detect_best_pattern(data.copy(), cfg)) == first


def test_unknown_mandatory_volume_input_fails_closed_with_evidence():
    cfg = load_strategy()
    bars = []
    for i in range(60):
        close = 100 - i * 0.5
        bars.append({"open": close + 0.2, "high": close + 0.5, "low": close - 0.5,
                     "close": close, "volume": 1000})
    bars[-1] = {"open": 70.0, "high": 70.2, "low": 67.0, "close": 70.1, "volume": None}
    data = pd.DataFrame(bars, index=pd.bdate_range(end="2026-09-19", periods=len(bars)))
    result = qualify_trade("TEST", data, cfg, date(2026, 9, 19))
    volume_gate = next(gate for gate in result.gate_results if gate.gate == "volume_confirmed")
    assert result.decision == Decision.NO_TRADE
    assert not volume_gate.passed
    assert volume_gate.evidence_ids
    assert result.pattern_observation_id is not None
