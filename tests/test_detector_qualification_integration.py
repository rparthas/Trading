from datetime import date
import json

import pandas as pd

from config import load_strategy
from data.db import get_db
from backtest.engine import run_backtest
from strategy.scanner import analyze_stock, scan_universe
from strategy.stages.generate_candidates import generate_candidates
from strategy.stages.persist_decisions import persist_decisions
from strategy.qualification import BASELINE_POLICY, FEATURE_POLICY, _qualification_pattern
from patterns.schema import Evidence, Feature, Observation, PatternSchema, Provenance
from models.trade import Direction


def _hammer_data():
    dates = pd.bdate_range(end="2026-09-19", periods=60)
    closes = [100 - index * 0.5 for index in range(60)]
    rows = [
        {"open": close + 0.2, "high": close + 0.5, "low": close - 0.5,
         "close": close, "volume": 1_000_000}
        for close in closes
    ]
    close = closes[-1]
    rows[-1] = {"open": close - 0.1, "high": close + 0.2, "low": close - 3.0,
                "close": close, "volume": 3_000_000}
    return pd.DataFrame(rows, index=dates)


def test_scan_persistence_links_observations_gates_and_scan_run(tmp_path, monkeypatch):
    import data.db

    monkeypatch.setattr(data.db, "DATABASE_PATH", tmp_path / "detector-audit.sqlite")
    data.db._db = None
    cfg = load_strategy()
    bars = _hammer_data()

    def loader(symbol, start, end):
        if symbol == "TEST":
            return bars[(bars.index >= pd.Timestamp(start)) & (bars.index <= pd.Timestamp(end))]
        return pd.DataFrame()

    result = scan_universe(
        date(2026, 9, 19), cfg=cfg, symbols=["TEST", "EMPTY"], loader=loader, write_audit=False,
    )
    assert len(result.analysis_details) == 2
    assert result.analysis_details[0]["pattern_observation_id"]
    persisted = persist_decisions(date(2026, 9, 19), result, strategy_version=cfg["version"])
    assert persisted["recorded_scan_rows"] == 2

    db = get_db()
    with db.transaction() as conn:
        scan_rows = conn.execute("SELECT id, run_id, symbol FROM scan_results ORDER BY symbol").fetchall()
        gate_rows = conn.execute("SELECT COUNT(*) FROM signal_evaluations").fetchone()[0]
        persisted_gates = conn.execute("SELECT evidence_ids FROM signal_evaluations").fetchall()
        positions = conn.execute("SELECT COUNT(*) FROM positions").fetchone()[0]
        orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        observation_rows = conn.execute("SELECT * FROM detector_observations").fetchall()

    assert len(scan_rows) == 2
    assert all(row["run_id"] == persisted["run_id"] for row in scan_rows)
    assert gate_rows > 0
    assert positions == orders == 0
    assert len(observation_rows) == 1
    assert observation_rows[0]["run_id"] == persisted["run_id"]
    assert observation_rows[0]["scan_id"] in {row["id"] for row in scan_rows}
    observation_evidence = {item["id"] for item in json.loads(observation_rows[0]["record_json"])["evidence"]}
    assert all(set(json.loads(row["evidence_ids"])).issubset(observation_evidence) for row in persisted_gates)
    assert any(json.loads(row["evidence_ids"]) for row in persisted_gates)
    db.close()
    data.db._db = None


def test_paper_scan_and_backtest_share_observation_and_next_session_entry():
    cfg = load_strategy()
    for gate in cfg["gates"].values():
        gate["type"] = "confirmatory"
    cfg["gates"]["pattern_detected"]["type"] = "mandatory"
    cfg["gates"]["prior_trend"]["type"] = "mandatory"
    bars = _hammer_data()
    signal_date = bars.index[-1].date()
    next_dates = pd.bdate_range(start=bars.index[-1] + pd.Timedelta(days=1), periods=3)
    future = pd.DataFrame(
        [{"open": 70.0, "high": 70.5, "low": 69.5, "close": 70.2, "volume": 1_000_000}] * 3,
        index=next_dates,
    )
    data = pd.concat([bars, future])

    def loader(symbol, start, end):
        return data[(data.index >= pd.Timestamp(start)) & (data.index <= pd.Timestamp(end))]

    direct = analyze_stock("TEST", signal_date, cfg=cfg, loader=loader)
    scan = scan_universe(signal_date, cfg=cfg, symbols=["TEST"], loader=loader, write_audit=False)
    candidate = generate_candidates(scan)["candidates"][0]
    backtest = run_backtest(["TEST"], signal_date, next_dates[-1].date(), cfg, loader=loader, initial_capital=1_000_000)

    assert direct.pattern_observation_id
    assert scan.analysis_details[0]["pattern_observation_id"] == direct.pattern_observation_id
    assert candidate["pattern_observation_id"] == direct.pattern_observation_id
    assert len(backtest.trades) == 1
    trade = backtest.trades[0]
    assert trade.pattern_observation_id == direct.pattern_observation_id
    assert trade.entry_date == next_dates[0].date()
    assert trade.entry_date > signal_date


def test_policy_selection_keeps_baseline_default_and_rejects_unknown():
    bars = _hammer_data()
    cfg = load_strategy()
    assert cfg.get("strategy_policy", BASELINE_POLICY) == BASELINE_POLICY
    legacy, policy = _qualification_pattern(bars, cfg, bars.index[-1].date())
    assert policy == BASELINE_POLICY
    assert legacy is not None
    cfg["strategy_policy"] = "not-a-policy"
    import pytest
    with pytest.raises(ValueError, match="unknown strategy_policy"):
        _qualification_pattern(bars, cfg, bars.index[-1].date())


def test_feature_policy_candidates_are_as_of_and_candidate_comparison_is_deterministic():
    # A compact rising series creates confirmed swings and an HH/HL structure.
    dates = pd.bdate_range("2025-01-01", periods=30)
    close = [100 + (i // 3) * 2 + (i % 3) * .2 for i in range(len(dates))]
    bars = pd.DataFrame({"open": close, "high": [x + 1 for x in close],
                         "low": [x - 1 for x in close], "close": close,
                         "volume": [1000] * len(close)}, index=dates)
    # Add alternating confirmed local extrema with progressively higher lows/highs.
    for i in range(2, 24, 2):
        bars.iloc[i, bars.columns.get_loc("high")] = close[i] + 3
        bars.iloc[i, bars.columns.get_loc("low")] = close[i] - 0.5
    as_of = dates[-3].date()
    feature_cfg = load_strategy()
    feature_cfg["strategy_policy"] = FEATURE_POLICY
    first, policy = _qualification_pattern(bars, feature_cfg, as_of)
    changed_future = bars.copy()
    changed_future.loc[dates[-2]:, ["open", "high", "low", "close"]] *= 5
    second, _ = _qualification_pattern(changed_future, feature_cfg, as_of)
    assert policy == FEATURE_POLICY
    assert (first.pattern, first.direction, first.stop_reference) == (
        second.pattern, second.direction, second.stop_reference
    ) if first and second else first is second

    # Feature policy still compares against the legacy candidate deterministically.
    legacy_cfg = load_strategy()
    legacy_cfg["strategy_policy"] = BASELINE_POLICY
    legacy, _ = _qualification_pattern(bars.loc[:pd.Timestamp(as_of)], legacy_cfg, as_of)
    feature_cfg = load_strategy()
    feature_cfg["strategy_policy"] = FEATURE_POLICY
    feature, _ = _qualification_pattern(bars.loc[:pd.Timestamp(as_of)], feature_cfg, as_of)
    baseline_symbols = {legacy.pattern} if legacy else set()
    feature_symbols = {feature.pattern} if feature else set()
    assert feature_symbols >= baseline_symbols
    assert feature is not None


def test_feature_policy_uses_causal_zone_and_pullback_candidates(monkeypatch):
    import strategy.qualification as qualification

    bars = _hammer_data()
    as_of = bars.index[-1].date()

    def observation(name, direction, features):
        typed_features = tuple(Feature(name=key, value=value) for key, value in features)
        evidence = tuple(Evidence(feature_id=item.id, source="test", status="confirmed") for item in typed_features)
        return PatternSchema(
            observation=Observation(
                pattern=name, direction=direction, strength=1, candle_index=len(bars) - 1,
                entry_reference=float(bars.iloc[-1]["close"]), stop_reference=60,
                feature_ids=tuple(item.id for item in typed_features),
                evidence_ids=tuple(item.id for item in evidence),
            ),
            features=typed_features, evidence=evidence,
            provenance=Provenance(source="test", observed_at=pd.Timestamp(as_of).to_pydatetime(),
                                  available_at=pd.Timestamp(as_of).to_pydatetime()),
        )

    zone = observation("support_resistance_zone", Direction.LONG,
                       (("zone_lower", 65.0), ("zone_upper", 75.0)))
    pullback = observation("pullback_depth", Direction.LONG,
                           (("impulse_start", 60.0), ("pullback_depth", 0.4)))
    monkeypatch.setattr(qualification, "detect_best_pattern", lambda *_: None)
    monkeypatch.setattr(qualification, "detect_structure_observations", lambda *_args, **_kwargs: ())
    monkeypatch.setattr(qualification, "detect_lifecycle_observations", lambda *_args, **_kwargs: (zone, pullback))
    cfg = load_strategy()
    cfg["strategy_policy"] = FEATURE_POLICY
    selected, _ = _qualification_pattern(bars, cfg, as_of)
    assert selected.pattern == "pullback_depth"  # stable priority over a zone
    assert selected.stop_reference == 60.0

    monkeypatch.setattr(qualification, "detect_lifecycle_observations", lambda *_args, **_kwargs: (zone,))
    selected, _ = _qualification_pattern(bars, cfg, as_of)
    assert selected.pattern == "support_resistance_zone"
    assert selected.stop_reference == 65.0

    # Later evidence cannot qualify before its availability date.
    late = pullback.model_copy(update={
        "provenance": pullback.provenance.model_copy(update={
            "available_at": pd.Timestamp(as_of + pd.Timedelta(days=1)).to_pydatetime()
        })
    })
    monkeypatch.setattr(qualification, "detect_lifecycle_observations", lambda *_args, **_kwargs: (late,))
    selected, _ = _qualification_pattern(bars, cfg, as_of)
    assert selected is None
