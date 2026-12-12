from datetime import date

import pandas as pd
import pytest

from models.trade import Direction
from paper.journal import load_journal
from paper.positions import open_paper_from_plan, refresh_paper_entries, close_paper_entry
from tests.test_paper import _sample_plan
from data.db import (get_db, PortfolioRepository, OrderRepository, PositionRepository,
                     ExecutionRepository, TransactionRepository, PortfolioSnapshotRepository)


class Bars:
    def __init__(self, frame):
        self.frame = frame

    def load_ohlcv(self, symbol, start, end):
        return self.frame


@pytest.fixture(autouse=True)
def isolated_journal(tmp_path, monkeypatch):
    monkeypatch.setattr("paper.journal.JOURNAL_PATH", tmp_path / "trades.json")
    monkeypatch.setattr("paper.journal.REJECTION_PATH", tmp_path / "rejections.json")
    import data.db
    monkeypatch.setattr("data.db.DATABASE_PATH", tmp_path / "lifecycle.db")
    data.db._db = None


def _entry(direction=Direction.LONG):
    updates = {"direction": direction, "scan_date": date(2026, 1, 2)}
    if direction == Direction.SHORT:
        updates.update({"stop": 105.0, "target": 90.0})
    plan = _sample_plan().model_copy(update=updates)
    entries, error = open_paper_from_plan([], plan)
    assert error is None
    return entries[0]


def _frame(day, *, open=100, high=105, low=95, close=100):
    return pd.DataFrame({"open": [open], "high": [high], "low": [low],
                         "close": [close], "volume": [1000]},
                        index=pd.DatetimeIndex([pd.Timestamp(day)]))


@pytest.mark.parametrize("direction,high,low,expected_reason,expected_balance", [
    (Direction.LONG, 111, 99, "target", 500100.0),
    (Direction.SHORT, 104, 89, "target", 500100.0),
])
def test_long_and_short_target_lifecycle_persists_journal_and_balance(
    direction, high, low, expected_reason, expected_balance
):
    entry = _entry(direction)
    refreshed = refresh_paper_entries([entry], as_of=date(2026, 1, 3),
                                       loader=Bars(_frame("2026-01-03", high=high, low=low)))
    closed = refreshed[0]
    assert closed["status"] == "closed"
    assert closed["exit_reason"] == expected_reason
    assert load_journal()[0]["id"] == closed["id"]
    balance = 500000 + sum(e.get("pnl", 0) for e in load_journal() if e["status"] == "closed")
    assert balance == expected_balance


def test_same_bar_stop_and_target_collision_uses_stop_and_missing_bar_keeps_position():
    entry = _entry()
    collision = refresh_paper_entries([entry], as_of=date(2026, 1, 3),
                                      loader=Bars(_frame("2026-01-03", high=121, low=89)))
    assert collision[0]["status"] == "closed"
    assert collision[0]["exit_reason"] == "stop"
    assert 500000 + collision[0]["pnl"] == 499950
    assert load_journal()[0]["exit_reason"] == "stop"

    open_entry = _entry()
    unchanged = refresh_paper_entries([open_entry], as_of=date(2026, 1, 3),
                                      loader=Bars(pd.DataFrame()))
    assert unchanged[0]["status"] == "open"
    assert 500000 + unchanged[0].get("unrealized_pnl", 0) == 500000
    assert load_journal()[0]["status"] == "open"


def test_manual_close_updates_balance_position_and_journal():
    entry = _entry()
    closed = close_paper_entry([entry], entry["id"], exit_price=105,
                               reason="manual", exit_date=date(2026, 1, 3))[0]
    assert closed["status"] == "closed"
    assert closed["exit_reason"] == "manual"
    assert 500000 + closed["pnl"] == 500050
    journal_entry = load_journal()[0]
    assert journal_entry["id"] == entry["id"]
    assert journal_entry["status"] == "closed"


def test_gap_order_cancels_without_execution_or_position_and_keeps_journal(tmp_path):
    from strategy.stages.evaluate_pending_orders import evaluate_pending_orders
    db = get_db()
    PortfolioRepository(db).create("p", "p", "main", 500000)
    orders = OrderRepository(db)
    orders.create("gap", "p", "GAP", "LONG", 100, 90, 120, 1, 2, "test",
                  date(2026, 1, 2), "1")
    before = PortfolioSnapshotRepository(db).list(portfolio_id="p")
    class GapLoader:
        def load_ohlcv(self, symbol, start, end):
            return _frame("2026-01-03", open=89, high=95, low=88, close=92)
    result = evaluate_pending_orders(date(2026, 1, 3), loader=GapLoader(), portfolio_id="p")
    assert result["cancelled"] == 1
    assert orders.get("gap")["status"] == "cancelled"
    assert PositionRepository(db).list(portfolio_id="p", status="open") == []
    assert ExecutionRepository(db).list_by_order("gap") == []
    assert TransactionRepository(db).list(portfolio_id="p") == []
    assert PortfolioSnapshotRepository(db).list(portfolio_id="p") == before
    assert load_journal() == []


def test_rerun_after_interruption_keeps_single_pending_order(tmp_path):
    from strategy.stages.generate_paper_orders import generate_paper_orders
    db = get_db()
    PortfolioRepository(db).create("p", "p", "main", 500000)
    candidate = {"symbol": "RESUME", "direction": "LONG", "entry": 100,
                 "stop": 99, "target": 110, "shares": 1, "rr": 2}
    cfg = {"risk": {"account_size": 500000, "max_risk_per_trade_pct": .5,
                    "max_position_pct": 10, "max_open_positions": 5,
                    "max_gross_exposure_pct": 100, "max_short_exposure_pct": 50}}
    first = generate_paper_orders([candidate], date(2026, 1, 2), cfg=cfg, portfolio_id="p")
    second = generate_paper_orders([candidate], date(2026, 1, 2), cfg=cfg, portfolio_id="p")
    assert first["generated_count"] == 1
    assert second["orders"][0]["status"] == "existing"
    assert len(OrderRepository(db).list(portfolio_id="p", status="pending")) == 1
    assert PositionRepository(db).list(portfolio_id="p", status="open") == []
    assert PortfolioSnapshotRepository(db).list(portfolio_id="p") == []
    assert load_journal() == []
