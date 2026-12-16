from datetime import date

import pandas as pd
import pytest

from strategy.stages.validate_universe import validate_universe


@pytest.fixture(autouse=True)
def isolated_quality_db(tmp_path, monkeypatch):
    import data.db
    monkeypatch.setattr("data.db.DATABASE_PATH", tmp_path / "quality.db")
    data.db._db = None
    yield
    data.db._db = None


def _bars(dates):
    return pd.DataFrame({"open": [10.] * len(dates), "high": [11.] * len(dates),
                         "low": [9.] * len(dates), "close": [10.] * len(dates),
                         "volume": [100.] * len(dates)}, index=pd.to_datetime(dates))


class Loader:
    def __init__(self, frames):
        self.frames = frames

    def load_ohlcv(self, symbol, start, end):
        value = self.frames[symbol]
        if isinstance(value, Exception):
            raise value
        return value


def test_quality_stage_records_outage_stale_malformed_and_partial_coverage():
    session = date(2026, 1, 8)
    frames = {
        "GOOD": _bars(["2026-01-07", "2026-01-08"]),
        "OUTAGE": RuntimeError("provider down"),
        "STALE": _bars(["2026-01-01"]),
        "BAD": _bars(["2026-01-07", "2026-01-08"]),
    }
    frames["BAD"].loc[pd.Timestamp("2026-01-08"), "high"] = 8
    result = validate_universe(session, symbols=list(frames), loader=Loader(frames),
                               cfg={"timeframe": {"lookback_months": 1}})
    reasons = dict(result["data_quality_issues"])
    assert result["valid_symbols"] == ["GOOD"]
    assert "load error" in reasons["OUTAGE"]
    assert "stale data" in reasons["STALE"]
    assert "malformed bars" in reasons["BAD"]
    assert set(result["missing_symbols"]) == {"OUTAGE", "STALE", "BAD"}
    from data.db import AuditEventRepository, get_db
    recorded = [dict(row) for row in AuditEventRepository(get_db()).list(event_type="market_data_quality")]
    assert {row["entity_id"] for row in recorded} == {"OUTAGE", "STALE", "BAD"}


def test_cross_symbol_calendar_detects_missing_session():
    session = date(2026, 1, 8)
    frames = {
        "GAPPED": _bars(["2026-01-06", "2026-01-08"]),
        "REFERENCE": _bars(["2026-01-06", "2026-01-07", "2026-01-08"]),
    }
    result = validate_universe(session, symbols=list(frames), loader=Loader(frames),
                               cfg={"timeframe": {"lookback_months": 1}})
    reasons = dict(result["data_quality_issues"])
    assert "GAPPED" not in result["valid_symbols"]
    assert "missing session bars" in reasons["GAPPED"]


def test_cross_symbol_calendar_ignores_dates_seen_only_in_one_symbol():
    session = date(2026, 1, 8)
    frames = {
        "A": _bars(["2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]),
        "B": _bars(["2026-01-06", "2026-01-07", "2026-01-08"]),
        "C": _bars(["2026-01-06", "2026-01-07", "2026-01-08"]),
    }
    result = validate_universe(session, symbols=list(frames), loader=Loader(frames),
                               cfg={"timeframe": {"lookback_months": 1}})
    assert result["valid"] is True
    assert result["valid_symbols"] == list(frames)


def test_cross_symbol_calendar_uses_majority_sessions_not_symbol_union():
    session = date(2026, 1, 8)
    frames = {
        "GAPPED": _bars(["2026-01-06", "2026-01-08"]),
        "REFERENCE1": _bars(["2026-01-06", "2026-01-07", "2026-01-08"]),
        "REFERENCE2": _bars(["2026-01-06", "2026-01-07", "2026-01-08"]),
    }
    result = validate_universe(session, symbols=list(frames), loader=Loader(frames),
                               cfg={"timeframe": {"lookback_months": 1}})
    reasons = dict(result["data_quality_issues"])
    assert "GAPPED" in result["missing_symbols"]
    assert "missing session bars: 2026-01-07" in reasons["GAPPED"]
    assert "REFERENCE1" in result["valid_symbols"]
    assert "REFERENCE2" in result["valid_symbols"]


def test_partial_universe_scan_uses_only_quality_approved_symbols_and_keeps_position(tmp_path, monkeypatch):
    from strategy.run_daily import DailyTradingOrchestrator
    import strategy.run_daily as daily
    import paper.journal as journal

    monkeypatch.setattr(journal, "JOURNAL_PATH", tmp_path / "trades.json")
    monkeypatch.setattr(journal, "REJECTION_PATH", tmp_path / "rejections.json")
    existing = [{"id": "open-1", "type": "paper", "status": "open", "symbol": "HELD",
                 "direction": "LONG", "entry": 10, "stop": 9, "target": 12, "shares": 1,
                 "trade_date": "2026-01-07"}]
    journal.save_journal(existing)
    outage = validate_universe(date(2026, 1, 8), symbols=["OUTAGE"],
                               loader=Loader({"OUTAGE": RuntimeError("offline")}),
                               cfg={"timeframe": {"lookback_months": 1}})
    assert outage["valid_symbols"] == []
    assert journal.load_journal() == existing

    orchestrator = DailyTradingOrchestrator(run_date=date(2026, 1, 8), config={})
    orchestrator.session_date = date(2026, 1, 8)
    orchestrator._cfg = {}
    orchestrator._stage_results["stage3_validate_universe"] = outage
    called = {}
    def fake_scan(session_date, **kwargs):
        called["symbols"] = kwargs["symbols"]
        return {"scan_result": None, "candidates_count": 0}
    monkeypatch.setattr(daily, "run_nifty100_scan", fake_scan)
    assert orchestrator._run_scan_stage()
    assert "symbols" not in called  # all candidates blocked on provider outage
