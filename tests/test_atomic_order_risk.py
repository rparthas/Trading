from datetime import date

from data.db import Database, OrderRepository, PortfolioRepository, PositionRepository, PortfolioSnapshotRepository


def _portfolio(tmp_path):
    db = Database(tmp_path / "risk.db")
    db.init_schema()
    PortfolioRepository(db).create("p", "p", "main", 1000)
    return db


def test_order_acceptance_persists_multi_limit_rejection_without_mutation(tmp_path):
    db = _portfolio(tmp_path)
    repo = OrderRepository(db)
    limits = {
        "max_risk_per_trade_pct": 0.5,
        "max_position_pct": 10,
        "max_open_positions": 5,
        "max_gross_exposure_pct": 100,
        "max_short_exposure_pct": 50,
    }
    repo.create("accepted", "p", "AAA", "SHORT", 10, 9, 12, 5, 2, "x", date(2026, 1, 2), "1", limits)
    before_positions = PositionRepository(db).list(portfolio_id="p")
    before_snapshots = PortfolioSnapshotRepository(db).list(portfolio_id="p")
    before_capital = PortfolioRepository(db).get("p")["initial_capital"]
    rejected_id = repo.create("rejected", "p", "BBB", "SHORT", 100, 90, 80, 10, 2, "x", date(2026, 1, 2), "1", limits)
    rejection = repo.rejection(rejected_id)
    assert rejection is not None
    assert "risk per trade" in rejection["reason"]
    assert "position size" in rejection["reason"]
    assert "gross exposure" in rejection["reason"]
    assert "short exposure" in rejection["reason"]
    assert repo.get(rejected_id) is None
    assert len(repo.list(portfolio_id="p", status="pending")) == 1
    assert PositionRepository(db).list(portfolio_id="p") == before_positions
    assert PortfolioSnapshotRepository(db).list(portfolio_id="p") == before_snapshots
    assert PortfolioRepository(db).get("p")["initial_capital"] == before_capital


def test_simultaneous_orders_reserve_exposure_atomically(tmp_path):
    db = _portfolio(tmp_path)
    repo = OrderRepository(db)
    limits = {"max_risk_per_trade_pct": 1, "max_position_pct": 10,
              "max_open_positions": 5, "max_gross_exposure_pct": 15,
              "max_short_exposure_pct": 50}
    repo.create("one", "p", "AAA", "LONG", 100, 99, 110, 1, 2, "x", date(2026, 1, 2), "1", limits)
    repo.create("two", "p", "BBB", "LONG", 100, 99, 110, 1, 2, "x", date(2026, 1, 2), "1", limits)
    assert repo.get("one") is not None
    assert repo.get("two") is None
    assert "gross exposure" in repo.rejection("two")["reason"]


def test_open_position_and_short_exposure_limits_are_enforced(tmp_path):
    db = _portfolio(tmp_path)
    repo = OrderRepository(db)
    one_slot = {"max_risk_per_trade_pct": 2, "max_position_pct": 10,
                "max_open_positions": 1, "max_gross_exposure_pct": 100,
                "max_short_exposure_pct": 50}
    repo.create("one", "p", "AAA", "LONG", 50, 49, 55, 1, 2, "x", date(2026, 1, 2), "1", one_slot)
    repo.create("two", "p", "BBB", "LONG", 50, 49, 55, 1, 2, "x", date(2026, 1, 2), "1", one_slot)
    assert "open positions" in repo.rejection("two")["reason"]

    short_limit = {"max_risk_per_trade_pct": 2, "max_position_pct": 100,
                   "max_open_positions": 5, "max_gross_exposure_pct": 200,
                   "max_short_exposure_pct": 5}
    repo.create("short", "p", "CCC", "SHORT", 100, 99, 110, 1, 2, "x", date(2026, 1, 2), "1", short_limit)
    assert "short exposure" in repo.rejection("short")["reason"]


def test_direct_execution_path_rejects_before_fill_or_position(tmp_path, monkeypatch):
    db = _portfolio(tmp_path)
    monkeypatch.setattr("data.db._db", db)
    from paper.execution import ExecutionEngine
    engine = ExecutionEngine()
    # Risk at the default 0.5% cap exceeds the ₹1,000 portfolio limit.
    result = engine.execute_order("AAA", "LONG", 10, 1000, date(2026, 1, 2),
                                  order_id="direct-rejected", stop=1, target=20)
    assert result["status"] == "rejected"
    assert engine.order_repo.rejection("direct-rejected") is not None
    assert engine.execution_repo.list_by_order("direct-rejected") == []
    assert PositionRepository(db).list(portfolio_id="paper_trading") == []


def test_legacy_database_order_api_persists_rejection(tmp_path, monkeypatch):
    from decimal import Decimal
    import sys
    from types import SimpleNamespace
    class NullLogger:
        def __getattr__(self, name):
            return lambda *args, **kwargs: None
    monkeypatch.setitem(sys.modules, "structlog", SimpleNamespace(get_logger=lambda name: NullLogger()))
    from data.database import TradingDatabase
    db = TradingDatabase(tmp_path / "legacy.db")
    portfolio_id = db.create_portfolio("legacy", Decimal("1000"))
    rejected = db.create_order(portfolio_id, "legacy-rej", "AAA", "SHORT",
                               quantity=100, price=Decimal("100"),
                               stop_price=Decimal("110"), target_price=Decimal("80"))
    order = db.get_order("legacy-rej")
    assert rejected is not None
    assert order["status"] == "REJECTED"
    assert "risk per trade" in order["reason"]
    assert "position size" in order["reason"]
    assert db.conn.execute("SELECT * FROM positions WHERE portfolio_id = ?", (portfolio_id,)).fetchall() == []
    db.close()
