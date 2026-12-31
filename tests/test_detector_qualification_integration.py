from datetime import date
import json

import pandas as pd

from config import load_strategy
from data.db import get_db
from backtest.engine import run_backtest
from strategy.scanner import analyze_stock, scan_universe
from strategy.stages.generate_candidates import generate_candidates
from strategy.stages.persist_decisions import persist_decisions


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
