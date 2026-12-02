"""Tests for the paper trading execution engine."""

from datetime import date

import pandas as pd
import pytest

from data.db import get_db, ExecutionRepository
from models.trade import Direction
from paper.execution import (
    ExecutionEngine,
    OrderStatus,
    SlippageType,
)


@pytest.fixture
def execution_engine():
    """Create an execution engine with default settings."""
    return ExecutionEngine(
        slippage_type=SlippageType.PERCENTAGE,
        slippage_percent=0.1,  # 0.1% slippage
        slippage_fixed=0.0,
        transaction_cost_percent=0.05,  # 0.05% transaction cost
    )


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    """Use an isolated database for testing."""
    db_path = tmp_path / "test_trading.db"
    monkeypatch.setattr("data.db.DATABASE_PATH", db_path)
    # Reset the global database instance
    import data.db
    data.db._db = None


class TestExecutionEngineInit:
    """Tests for ExecutionEngine initialization."""

    def test_default_initialization(self):
        """Test default initialization values."""
        engine = ExecutionEngine()
        assert engine.slippage_type == SlippageType.PERCENTAGE
        assert engine.slippage_percent == 0.0
        assert engine.slippage_fixed == 0.0
        assert engine.transaction_cost_percent == 0.0
        assert engine.max_order_rejection is False

    def test_custom_initialization(self):
        """Test custom initialization values."""
        engine = ExecutionEngine(
            slippage_type=SlippageType.FIXED,
            slippage_percent=0.0,
            slippage_fixed=0.5,
            transaction_cost_percent=0.1,
            max_order_rejection=True,
        )
        assert engine.slippage_type == SlippageType.FIXED
        assert engine.slippage_fixed == 0.5
        assert engine.transaction_cost_percent == 0.1
        assert engine.max_order_rejection is True


class TestSlippageCalculation:
    """Tests for slippage calculation logic."""

    def test_percentage_slippage_long(self, execution_engine):
        """Test percentage slippage for LONG positions (adds to price)."""
        base_price = 100.0
        execution_engine.slippage_type = SlippageType.PERCENTAGE
        execution_engine.slippage_percent = 1.0

        result = execution_engine.calculate_slippage(base_price, "LONG")
        assert result == 101.0  # 100 + 1% = 101

    def test_percentage_slippage_short(self, execution_engine):
        """Test percentage slippage for SHORT positions (subtracts from price)."""
        base_price = 100.0
        execution_engine.slippage_type = SlippageType.PERCENTAGE
        execution_engine.slippage_percent = 1.0

        result = execution_engine.calculate_slippage(base_price, "SHORT")
        assert result == 99.0  # 100 - 1% = 99

    def test_fixed_slippage_long(self, execution_engine):
        """Test fixed slippage for LONG positions."""
        base_price = 100.0
        execution_engine.slippage_type = SlippageType.FIXED
        execution_engine.slippage_fixed = 0.5

        result = execution_engine.calculate_slippage(base_price, "LONG")
        assert result == 100.5

    def test_fixed_slippage_short(self, execution_engine):
        """Test fixed slippage for SHORT positions."""
        base_price = 100.0
        execution_engine.slippage_type = SlippageType.FIXED
        execution_engine.slippage_fixed = 0.5

        result = execution_engine.calculate_slippage(base_price, "SHORT")
        assert result == 99.5

    def test_zero_slippage(self, execution_engine):
        """Test that zero slippage returns unchanged price."""
        base_price = 100.0
        execution_engine.slippage_percent = 0.0

        result = execution_engine.calculate_slippage(base_price, "LONG")
        assert result == 100.0


class TestTransactionCost:
    """Tests for transaction cost calculation."""

    def test_transaction_cost_calculation(self, execution_engine):
        """Test transaction cost calculation."""
        execution_engine.transaction_cost_percent = 0.1

        cost = execution_engine.calculate_transaction_cost(
            price=100.0, quantity=100, direction="LONG"
        )
        expected = 100.0 * 100 * 0.001  # 0.1% of $10,000 = $10
        assert cost == expected

    def test_transaction_cost_short_position(self, execution_engine):
        """Test transaction cost is same regardless of direction."""
        execution_engine.transaction_cost_percent = 0.1

        cost_long = execution_engine.calculate_transaction_cost(
            price=100.0, quantity=50, direction="LONG"
        )
        cost_short = execution_engine.calculate_transaction_cost(
            price=100.0, quantity=50, direction="SHORT"
        )
        assert cost_long == cost_short


class TestOrderExecution:
    """Tests for order execution functionality."""

    def test_execute_long_order(self, execution_engine):
        """Test executing a LONG order."""
        result = execution_engine.execute_order(
            symbol="RELIANCE",
            direction="LONG",
            entry_price=100.0,
            quantity=10,
            stop=95.0,
            target=110.0,
        )

        assert result["symbol"] == "RELIANCE"
        assert result["direction"] == "LONG"
        assert result["quantity"] == 10
        assert result["status"] == OrderStatus.FILLED.value
        assert result["fill_price"] == 100.1  # 100 + 0.1% slippage

    def test_execute_short_order(self, execution_engine):
        """Test executing a SHORT order."""
        result = execution_engine.execute_order(
            symbol="TCS",
            direction="SHORT",
            entry_price=500.0,
            quantity=5,
        )

        assert result["symbol"] == "TCS"
        assert result["direction"] == "SHORT"
        assert result["quantity"] == 5
        assert result["status"] == OrderStatus.FILLED.value
        assert result["fill_price"] == 499.5  # 500 - 0.1% slippage

    def test_execution_is_persistent(self, execution_engine):
        """Test that execution is persisted to database."""
        result = execution_engine.execute_order(
            symbol="INFY",
            direction="LONG",
            entry_price=150.0,
            quantity=20,
        )

        # Verify execution was recorded via audit trail
        from data.db import get_db, AuditEventRepository
        db = get_db()
        audit_repo = AuditEventRepository(db)

        # Check audit trail
        events = audit_repo.list(entity_type="execution")
        assert any("RELIANCE" in e["details"] or "INFY" in e["details"] for e in events)


class TestPNLCalculation:
    """Tests for P&L calculation for long and short positions."""

    def test_long_pnl_profit(self, execution_engine):
        """Test LONG P&L calculation for profit."""
        pnl = execution_engine.calculate_pnl(
            direction="LONG",
            entry_price=100.0,
            exit_price=110.0,
            quantity=10,
            include_costs=False,
        )
        assert pnl == 100.0  # (110 - 100) * 10 = 100

    def test_long_pnl_loss(self, execution_engine):
        """Test LONG P&L calculation for loss."""
        pnl = execution_engine.calculate_pnl(
            direction="LONG",
            entry_price=100.0,
            exit_price=90.0,
            quantity=10,
            include_costs=False,
        )
        assert pnl == -100.0  # (90 - 100) * 10 = -100

    def test_short_pnl_profit(self, execution_engine):
        """Test SHORT P&L calculation for profit (price goes down)."""
        pnl = execution_engine.calculate_pnl(
            direction="SHORT",
            entry_price=100.0,
            exit_price=90.0,
            quantity=10,
            include_costs=False,
        )
        assert pnl == 100.0  # (100 - 90) * 10 = 100

    def test_short_pnl_loss(self, execution_engine):
        """Test SHORT P&L calculation for loss (price goes up)."""
        pnl = execution_engine.calculate_pnl(
            direction="SHORT",
            entry_price=100.0,
            exit_price=110.0,
            quantity=10,
            include_costs=False,
        )
        assert pnl == -100.0  # (100 - 110) * 10 = -100

    def test_pnl_with_costs(self, execution_engine):
        """Test P&L calculation includes transaction costs."""
        execution_engine.transaction_cost_percent = 0.1

        pnl = execution_engine.calculate_pnl(
            direction="LONG",
            entry_price=100.0,
            exit_price=110.0,
            quantity=100,
            include_costs=True,
        )

        # Gross P&L = 100 * 100 = 1000
        # Entry cost = 100 * 100 * 0.001 = 10
        # Exit cost = 110 * 100 * 0.001 = 11
        # Net P&L = 1000 - 10 - 11 = 979
        assert pnl == 979.0


class TestPositionClosure:
    """Tests for position closure functionality."""

    def test_close_long_position(self, execution_engine):
        """Test closing a LONG position."""
        # First execute an order to create a position
        exec_result = execution_engine.execute_order(
            symbol="RELIANCE",
            direction="LONG",
            entry_price=100.0,
            quantity=10,
        )
        position_id = exec_result["position_id"]

        # Close the position
        close_result = execution_engine.close_position(
            position_id=position_id,
            exit_price=110.0,
            exit_reason="target",
        )

        assert close_result["symbol"] == "RELIANCE"
        assert close_result["direction"] == "LONG"
        assert close_result["exit_reason"] == "target"

    def test_close_short_position(self, execution_engine):
        """Test closing a SHORT position."""
        exec_result = execution_engine.execute_order(
            symbol="TCS",
            direction="SHORT",
            entry_price=500.0,
            quantity=5,
        )
        position_id = exec_result["position_id"]

        close_result = execution_engine.close_position(
            position_id=position_id,
            exit_price=450.0,
            exit_reason="target",
        )

        assert close_result["symbol"] == "TCS"
        assert close_result["direction"] == "SHORT"


class TestProcessNextSessionOpen:
    """Tests for processing signals at next session open."""

    def test_process_signals_at_next_open(self, execution_engine):
        """Test processing multiple signals at next session open."""
        signals = [
            {
                "symbol": "RELIANCE",
                "direction": "LONG",
                "entry_price": 100.0,
                "quantity": 10,
                "strategy_version": "1.0.0",
            },
            {
                "symbol": "TCS",
                "direction": "SHORT",
                "entry_price": 500.0,
                "quantity": 5,
                "strategy_version": "1.0.0",
            },
        ]

        executions = execution_engine.process_next_session_open(signals)

        assert len(executions) == 2
        assert executions[0]["symbol"] == "RELIANCE"
        assert executions[1]["symbol"] == "TCS"

    def test_execution_uses_market_data_close(self, execution_engine):
        """Test that execution uses last close from market data."""
        signals = [
            {
                "symbol": "RELIANCE",
                "direction": "LONG",
                "entry_price": 100.0,  # This should be overridden
                "quantity": 10,
                "strategy_version": "1.0.0",
            }
        ]

        market_data = {
            "RELIANCE": pd.DataFrame({
                "open": [102.0],
                "high": [103.0],
                "low": [101.0],
                "close": [102.5],
            }, index=[pd.Timestamp("2024-01-03")])
        }

        execution_engine.slippage_percent = 0.0
        executions = execution_engine.process_next_session_open(signals, market_data)

        # Entry price should be the last close from market data
        assert executions[0]["fill_price"] == 102.5


class TestOrderRejection:
    """Tests for order rejection handling."""

    def test_handle_order_rejection(self, execution_engine):
        """Test handling order rejection."""
        rejection = execution_engine.handle_order_rejection(
            order_id="test-order-123",
            reason="insufficient_margin",
        )

        assert rejection["status"] == OrderStatus.REJECTED.value
        assert rejection["reason"] == "insufficient_margin"


class TestMissingDataHandling:
    """Tests for missing data handling."""

    def test_handle_missing_data(self, execution_engine):
        """Test handling missing market data (order stays pending)."""
        signal = {
            "symbol": "UNKNOWN",
            "direction": "LONG",
            "entry_price": 100.0,
            "quantity": 10,
        }

        result = execution_engine.handle_missing_data(signal)

        assert result["status"] == OrderStatus.PENDING.value
        assert result["reason"] == "missing_data"
        assert result["symbol"] == "UNKNOWN"


class TestAuditTrail:
    """Tests for audit trail functionality."""

    def test_audit_trail_recorded(self, execution_engine):
        """Test that all executions create audit trail entries."""
        from data.db import get_db, AuditEventRepository

        db = get_db()
        audit_repo = AuditEventRepository(db)

        # Execute an order
        execution_engine.execute_order(
            symbol="RELIANCE",
            direction="LONG",
            entry_price=100.0,
            quantity=10,
        )

        # Check audit events
        events = audit_repo.list(entity_type="execution")
        assert len(events) > 0

    def test_position_closure_audit(self, execution_engine):
        """Test that position closure creates audit event."""
        from data.db import get_db, AuditEventRepository

        db = get_db()
        audit_repo = AuditEventRepository(db)

        # Execute and close
        exec_result = execution_engine.execute_order(
            symbol="RELIANCE",
            direction="LONG",
            entry_price=100.0,
            quantity=10,
        )

        execution_engine.close_position(
            position_id=exec_result["position_id"],
            exit_price=110.0,
        )

        events = audit_repo.list(entity_type="position")
        assert len(events) > 0


class TestDeterministicExecution:
    """Tests for deterministic execution behavior."""

    def test_slippage_applied_deterministically(self, execution_engine):
        """Test that slippage is applied consistently in same direction."""
        execution_engine.slippage_type = SlippageType.FIXED
        execution_engine.slippage_fixed = 0.5

        # Execute multiple LONG orders at same price
        result1 = execution_engine.execute_order(
            symbol="A",
            direction="LONG",
            entry_price=100.0,
            quantity=10,
        )
        result2 = execution_engine.execute_order(
            symbol="B",
            direction="LONG",
            entry_price=100.0,
            quantity=10,
        )

        # Both should have same fill price due to same slippage
        assert result1["fill_price"] == result2["fill_price"]

    def test_short_slippage_direction(self, execution_engine):
        """Test that short order slippage direction is correct."""
        execution_engine.slippage_type = SlippageType.FIXED
        execution_engine.slippage_fixed = 1.0

        long_result = execution_engine.execute_order(
            symbol="LONGSYM",
            direction="LONG",
            entry_price=100.0,
            quantity=10,
        )

        short_result = execution_engine.execute_order(
            symbol="SHORTSYM",
            direction="SHORT",
            entry_price=100.0,
            quantity=10,
        )

        # Long: 100 + 1 = 101, Short: 100 - 1 = 99
        assert long_result["fill_price"] == 101.0
        assert short_result["fill_price"] == 99.0


class TestOrderStatus:
    """Tests for order status enumeration."""

    def test_order_status_values(self):
        """Test OrderStatus enum values."""
        assert OrderStatus.PENDING.value == "pending"
        assert OrderStatus.FILLED.value == "filled"
        assert OrderStatus.REJECTED.value == "rejected"
        assert OrderStatus.CANCELLED.value == "cancelled"


class TestSlippageType:
    """Tests for SlippageType enumeration."""

    def test_slippage_type_values(self):
        """Test SlippageType enum values."""
        assert SlippageType.PERCENTAGE.value == "percentage"
        assert SlippageType.FIXED.value == "fixed"
        assert SlippageType.VOLATILITY_BASED.value == "volatility_based"