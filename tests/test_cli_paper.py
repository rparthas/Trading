"""Tests for paper trading CLI commands."""

import json
import sqlite3
import tempfile
from datetime import date, datetime
from pathlib import Path

import pytest

# Import CLI functions directly for testing
from cli.main import (
    _to_dict,
    _load_positions_from_db,
    _load_orders_from_db,
    _load_transactions_from_db,
    _load_portfolio_summary,
    cmd_paper_positions_db,
    cmd_paper_orders,
    cmd_paper_portfolio,
    cmd_paper_trades,
)
from data.db import (
    Database,
    PortfolioRepository,
    PositionRepository,
    OrderRepository,
    TransactionRepository,
    PortfolioSnapshotRepository,
)


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        db = Database(db_path)
        db.init_schema()
        yield db


@pytest.fixture
def populated_db(temp_db):
    """Create a database with test data."""
    portfolio_repo = PortfolioRepository(temp_db)
    pos_repo = PositionRepository(temp_db)
    order_repo = OrderRepository(temp_db)
    txn_repo = TransactionRepository(temp_db)
    snapshot_repo = PortfolioSnapshotRepository(temp_db)
    
    # Create portfolios
    portfolio_repo.create(
        portfolio_id="test-portfolio-1",
        name="Test Portfolio 1",
        type="main",
        initial_capital=100000.0,
        currency="USD"
    )
    portfolio_repo.create(
        portfolio_id="test-portfolio-2", 
        name="Test Portfolio 2",
        type="experimental",
        initial_capital=50000.0,
        currency="USD"
    )
    
    # Create orders first (positions depend on them via foreign key)
    # Orders for portfolio 1
    order_repo.create(
        order_id="order-1",
        portfolio_id="test-portfolio-1",
        symbol="HDFCBANK",
        direction="LONG",
        entry=500.0,
        stop=495.0,
        target=510.0,
        shares=10,
        rr=2.0,
        pattern="test_pattern",
        scan_date=date(2024, 1, 3),
        strategy_version="v1.0",
    )
    
    order_repo.create(
        order_id="order-3",
        portfolio_id="test-portfolio-1",
        symbol="INFY",
        direction="LONG",
        entry=45.0,
        stop=40.0,
        target=55.0,
        shares=20,
        rr=2.0,
        pattern="test_pattern",
        scan_date=date(2023, 12, 1),
        strategy_version="v1.0",
    )
    
    # Order for portfolio 2
    order_repo.create(
        order_id="order-4",
        portfolio_id="test-portfolio-2",
        symbol="ICICIBANK",
        direction="SHORT",
        entry=600.0,
        stop=610.0,
        target=590.0,
        shares=5,
        rr=2.0,
        pattern="test_pattern",
        scan_date=date(2024, 1, 2),
        strategy_version="v1.0",
    )
    
    # Create open positions using PositionRepository.open()
    pos_repo.open(
        position_id="pos-1",
        portfolio_id="test-portfolio-1",
        order_id="order-1",
        symbol="RELIANCE",
        direction="LONG",
        entry_date=date(2024, 1, 1),
        entry_price=100.0,
        stop=95.0,
        target=110.0,
        shares=10,
        max_holding_days=5,
    )
    
    # Create another order-position pair for TCS
    order_repo.create(
        order_id="order-5",
        portfolio_id="test-portfolio-1",
        symbol="TCS",
        direction="SHORT",
        entry=55.0,
        stop=58.0,
        target=50.0,
        shares=5,
        rr=2.0,
        pattern="test_pattern",
        scan_date=date(2024, 1, 2),
        strategy_version="v1.0",
    )
    
    pos_repo.open(
        position_id="pos-2",
        portfolio_id="test-portfolio-1",
        order_id="order-5",
        symbol="TCS",
        direction="SHORT",
        entry_date=date(2024, 1, 2),
        entry_price=50.0,
        stop=55.0,
        target=45.0,
        shares=5,
        max_holding_days=5,
    )
    
    # Create a closed position
    pos_repo.open(
        position_id="pos-3",
        portfolio_id="test-portfolio-1",
        order_id="order-3",
        symbol="INFY",
        direction="LONG",
        entry_date=date(2023, 12, 1),
        entry_price=50.0,
        stop=45.0,
        target=55.0,
        shares=20,
        max_holding_days=5,
    )
    pos_repo.close(
        position_id="pos-3",
        exit_date=date(2023, 12, 5),
        exit_price=55.0,
        exit_reason="target",
        realized_pnl=100.0,
    )
    
    # Update order-4 to filled
    order_repo.update_status("order-4", "filled")
    
    # Create transactions
    txn_repo.record(
        transaction_id="txn-1",
        portfolio_id="test-portfolio-1",
        transaction_date=date(2024, 1, 3),
        transaction_type="ENTRY",
        amount=10000.0,
        symbol="RELIANCE",
        quantity=10,
        order_id="order-1",
        position_id="pos-1",
    )
    
    # Create a snapshot
    snapshot_repo.record(
        portfolio_id="test-portfolio-1",
        snapshot_date=date(2024, 1, 15),
        cash=99000.0,
        long_market_value=10000.0,
        short_market_value=0.0,
        total_equity=109000.0,
        realized_pnl=100.0,
        unrealized_pnl=0.0,
        gross_exposure=10000.0,
        net_exposure=10000.0,
    )
    
    return temp_db


class TestToDict:
    """Tests for the _to_dict helper function."""
    
    def test_converts_sqlite_row(self):
        """Test that sqlite3.Row is converted to dict."""
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row  # Enable Row factory like Database does
        conn.execute("CREATE TABLE test (id TEXT, name TEXT)")
        conn.execute("INSERT INTO test VALUES ('test-id', 'Test Name')")
        conn.commit()
        row = conn.execute("SELECT * FROM test").fetchone()
        
        result = _to_dict(row)
        assert isinstance(result, dict)
        assert result["id"] == "test-id"
        assert result["name"] == "Test Name"
    
    def test_converts_dict(self):
        """Test that dict is passed through."""
        original = {"id": "test-id", "name": "Test Name"}
        result = _to_dict(original)
        assert result == original
        assert isinstance(result, dict)


class TestLoadPositionsFromDb:
    """Tests for _load_positions_from_db function."""
    
    def test_loads_all_positions(self, populated_db):
        """Test loading all positions."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            positions = _load_positions_from_db(portfolio_id="test-portfolio-1")
            assert len(positions) == 3  # 2 open + 1 closed
        finally:
            main_module._get_db = original_get_db
        
    def test_filters_by_direction(self, populated_db):
        """Test filtering positions by direction."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            long_positions = _load_positions_from_db(
                portfolio_id="test-portfolio-1", 
                direction="LONG"
            )
            assert len(long_positions) == 2  # 1 open + 1 closed
            
            short_positions = _load_positions_from_db(
                portfolio_id="test-portfolio-1",
                direction="SHORT"
            )
            assert len(short_positions) == 1
        finally:
            main_module._get_db = original_get_db
        
    def test_filters_by_status(self, populated_db):
        """Test filtering positions by status."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            open_positions = _load_positions_from_db(
                portfolio_id="test-portfolio-1",
                status="open"
            )
            assert len(open_positions) == 2
            
            closed_positions = _load_positions_from_db(
                portfolio_id="test-portfolio-1",
                status="closed"
            )
            assert len(closed_positions) == 1
        finally:
            main_module._get_db = original_get_db
        
    def test_filters_by_symbol(self, populated_db):
        """Test filtering positions by symbol."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            positions = _load_positions_from_db(
                portfolio_id="test-portfolio-1",
                symbol="RELIANCE"
            )
            assert len(positions) == 1
            assert positions[0]["symbol"] == "RELIANCE"
        finally:
            main_module._get_db = original_get_db
        
    def test_returns_empty_for_no_match(self, populated_db):
        """Test that empty list is returned when no positions match."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            positions = _load_positions_from_db(
                portfolio_id="test-portfolio-2",  # No positions in this portfolio
                symbol="NONEXISTENT"
            )
            assert positions == []
        finally:
            main_module._get_db = original_get_db


class TestLoadOrdersFromDb:
    """Tests for _load_orders_from_db function."""
    
    def test_loads_all_orders(self, populated_db):
        """Test loading all orders."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            orders = _load_orders_from_db(portfolio_id="test-portfolio-1")
            assert len(orders) == 3  # order-1, order-3, order-5 pending
        finally:
            main_module._get_db = original_get_db
        
    def test_filters_by_status(self, populated_db):
        """Test filtering orders by status."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            pending = _load_orders_from_db(
                portfolio_id="test-portfolio-1",
                status="pending"
            )
            assert len(pending) == 3
            
            filled = _load_orders_from_db(
                portfolio_id="test-portfolio-2",
                status="filled"
            )
            assert len(filled) == 1
        finally:
            main_module._get_db = original_get_db
        
    def test_returns_empty_for_no_match(self, populated_db):
        """Test that empty list is returned when no orders match."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            orders = _load_orders_from_db(
                portfolio_id="test-portfolio-1",
                status="rejected"
            )
            assert orders == []
        finally:
            main_module._get_db = original_get_db


class TestLoadTransactionsFromDb:
    """Tests for _load_transactions_from_db function."""
    
    def test_loads_all_transactions(self, populated_db):
        """Test loading all transactions."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            transactions = _load_transactions_from_db(portfolio_id="test-portfolio-1")
            assert len(transactions) == 1
        finally:
            main_module._get_db = original_get_db
        
    def test_filters_by_symbol(self, populated_db):
        """Test filtering transactions by symbol."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            transactions = _load_transactions_from_db(
                portfolio_id="test-portfolio-1",
                symbol="RELIANCE"
            )
            assert len(transactions) == 1
            assert transactions[0]["symbol"] == "RELIANCE"
        finally:
            main_module._get_db = original_get_db
        
    def test_returns_empty_for_no_match(self, populated_db):
        """Test that empty list is returned when no transactions match."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            transactions = _load_transactions_from_db(
                portfolio_id="test-portfolio-1",
                symbol="NONEXISTENT"
            )
            assert transactions == []
        finally:
            main_module._get_db = original_get_db


class TestLoadPortfolioSummary:
    """Tests for _load_portfolio_summary function."""
    
    def test_returns_empty_for_nonexistent_portfolio(self, temp_db):
        """Test that empty dict is returned for non-existent portfolio."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: temp_db
        
        try:
            result = _load_portfolio_summary("nonexistent-portfolio")
            assert result == {}
        finally:
            main_module._get_db = original_get_db


class TestCmdPaperPositionsDb:
    """Tests for cmd_paper_positions_db CLI command."""
    
    def test_returns_error_for_nonexistent_portfolio(self, populated_db, capsys):
        """Test that error is returned for non-existent portfolio."""
        import cli.main as main_module
        original_get_db = main_module._get_db
        main_module._get_db = lambda: populated_db
        
        try:
            # Create mock args
            class Args:
                portfolio = "nonexistent"
                format = "text"
                direction = None
                status = None
                symbol = None
            
            result = cmd_paper_positions_db(Args())
            assert result == 1
            captured = capsys.readouterr()
            assert "not found" in captured.err
        finally:
            main_module._get_db = original_get_db


def test_legacy_positions_command_reads_database(monkeypatch, tmp_path, capsys):
    import data.db
    import paper.journal
    from cli.main import cmd_paper_positions
    monkeypatch.setattr("data.db.DATABASE_PATH", tmp_path / "paper.db")
    data.db._db = None
    monkeypatch.setattr(paper.journal, "JOURNAL_PATH", tmp_path / "trades.json")
    paper.journal.save_journal_to_db([
        {"id": "db-position", "type": "paper", "status": "open", "symbol": "DBCO",
         "direction": "LONG", "entry": 10, "shares": 2}
    ])
    # Divergent cache content must not affect CLI output.
    paper.journal.JOURNAL_PATH.write_text("[]")

    class Args:
        direction = None
        status = None
        format = "json"

    assert cmd_paper_positions(Args()) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["entries"][0]["id"] == "db-position"
