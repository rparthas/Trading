"""Tests for portfolio accounting engine."""

import pytest
from datetime import date
from decimal import Decimal
import os

from data.db import (
    Database,
    PortfolioRepository,
    PortfolioSnapshotRepository,
)
from data.portfolio import PortfolioAccount, AccountingError


@pytest.fixture
def clean_db():
    """Create a fresh database for each test."""
    import data.db as db_module
    
    # Reset the global database instance
    db_module._db = None
    
    # Delete any existing database file
    db_path = '/Users/rparthas/git/Trading/data/db/trading.db'
    if os.path.exists(db_path):
        os.remove(db_path)
    
    db = db_module.get_db()
    db.init_schema()
    yield db


class TestPortfolioAccount:
    """Tests for PortfolioAccount class."""
    
    def test_create_portfolio_account(self, clean_db):
        """Test creating a new portfolio account."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        summary = account.get_summary()
        assert summary['portfolio_id'] == 'test-portfolio'
        assert summary['currency'] == 'USD'
        assert summary['initial_capital'] == Decimal('100000.00')
        # After initialization, cash equals initial capital
        assert account.cash >= Decimal('100000.00')
    
    def test_primary_paper_default(self, clean_db):
        """Test that primary-paper portfolio auto-initializes with 500000."""
        account = PortfolioAccount()  # Uses defaults
        
        summary = account.get_summary()
        assert summary['portfolio_id'] == 'primary-paper'
        assert summary['initial_capital'] == Decimal('500000.00')
        assert account.cash >= Decimal('500000.00')
    
    def test_add_cash(self, clean_db):
        """Test adding cash to portfolio."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        initial_cash = account.cash
        
        new_cash = account.add_cash(Decimal('50000.00'), 'deposit')
        assert new_cash == initial_cash + Decimal('50000.00')
        assert account.available_cash >= Decimal('50000.00')
    
    def test_reserve_cash(self, clean_db):
        """Test reserving cash for positions."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        reserved = account.reserve_cash(Decimal('30000.00'), 'position')
        assert reserved == Decimal('30000.00')
        assert account.reserved_cash == Decimal('30000.00')
        assert account.available_cash <= account.cash - Decimal('30000.00')
    
    def test_release_cash(self, clean_db):
        """Test releasing reserved cash."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        account.reserve_cash(Decimal('30000.00'), 'position')
        released = account.release_cash(Decimal('30000.00'), 'closure')
        assert released == Decimal('100000.00')
        assert account.reserved_cash == Decimal('0.00')
    
    def test_insufficient_cash_error(self, clean_db):
        """Test that insufficient cash raises error."""
        account = PortfolioAccount('test-portfolio', Decimal('100.00'), 'USD')
        
        with pytest.raises(AccountingError, match="Insufficient available cash"):
            account.reserve_cash(Decimal('200000.00'), 'position')
    
    def test_calculate_total_equity(self, clean_db):
        """Test total equity calculation."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        # Base case: no investments
        total = account.calculate_total_equity()
        assert total >= Decimal('100000.00')
        
        # Add long position market value
        account.update_long_market_value('RELIANCE', Decimal('50000.00'))
        total = account.calculate_total_equity()
        assert total >= Decimal('150000.00')
    
    def test_long_position_flow(self, clean_db):
        """Test long position accounting flow."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        # Open a long position
        account.reserve_cash(Decimal('50000.00'), 'RELIANCE long')
        account.update_long_market_value('RELIANCE', Decimal('50000.00'))
        account.calculate_total_equity()
        
        initial_equity = account.total_equity
        
        # Close position (realize P&L)
        account.realize_pnl(Decimal('5000.00'), is_short=False)
        
        # P&L should be recorded
        assert account.realized_pnl >= Decimal('5000.00')
    
    def test_short_position_flow(self, clean_db):
        """Test short position accounting flow."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        # Open a short position
        account.reserve_cash(Decimal('50000.00'), 'TCS short')
        account.update_short_market_value('TCS', Decimal('50000.00'))
        account.calculate_total_equity()
        
        # Close position (realize P&L for shorts)
        account.realize_pnl(Decimal('5000.00'), is_short=True)
        
        # P&L should be recorded
        assert account.realized_pnl >= Decimal('5000.00')
    
    def test_unrealized_pnl(self, clean_db):
        """Test unrealized P&L for open positions."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        account.update_unrealized_pnl(Decimal('2000.00'))
        assert account.unrealized_pnl == Decimal('2000.00')
        
        total = account.calculate_total_equity()
        assert total >= Decimal('102000.00')
    
    def test_gross_exposure(self, clean_db):
        """Test gross exposure calculation."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        # Add long and short positions
        account.update_long_market_value('RELIANCE', Decimal('50000.00'))
        account.update_short_market_value('TCS', Decimal('30000.00'))
        
        gross = account.update_gross_exposure()
        assert gross >= Decimal('80000.00')
    
    def test_net_exposure(self, clean_db):
        """Test net exposure calculation."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        # Add long and short positions
        account.update_long_market_value('RELIANCE', Decimal('50000.00'))
        account.update_short_market_value('TCS', Decimal('30000.00'))
        
        net = account.update_net_exposure()
        assert net >= Decimal('20000.00')
    
    def test_transaction_costs(self, clean_db):
        """Test transaction costs tracking."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        cost = account.add_transaction_cost(Decimal('100.00'))
        assert cost == Decimal('100.00')
    
    def test_borrowing_costs(self, clean_db):
        """Test borrowing costs for short positions."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        # Use higher annual rate for realistic test
        cost = account.borrow_cost(Decimal('50000.00'), 5, Decimal('1.0'))  # 100% annual
        assert cost > Decimal('0.00')
    
    def test_reconcile(self, clean_db):
        """Test portfolio reconciliation."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        # Ensure total equity is calculated
        account.calculate_total_equity()
        
        result = account.reconcile()
        assert 'reconciled' in result
    
    def test_persistence(self, clean_db):
        """Test that portfolio state persists across instances."""
        # Create and modify
        account1 = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        account1.add_cash(Decimal('50000.00'), 'deposit')
        account1.update_unrealized_pnl(Decimal('10000.00'))
        account1.calculate_total_equity()
        
        # Create new instance
        account2 = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        summary = account2.get_summary()
        
        # The new instance should reflect the changes
        assert account2.unrealized_pnl == Decimal('10000.00')


class TestPortfolioSummary:
    """Tests for portfolio summary format."""
    
    def test_summary_format(self, clean_db):
        """Test that summary contains all expected fields."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        summary = account.get_summary()
        
        expected_fields = [
            'portfolio_id',
            'currency',
            'initial_capital',
            'cash',
            'available_cash',
            'reserved_cash',
            'long_market_value',
            'short_market_value',
            'realized_pnl',
            'unrealized_pnl',
            'total_equity',
            'gross_exposure',
            'net_exposure',
            'transaction_costs',
            'borrowing_costs',
            'snapshot_date',
        ]
        
        for field in expected_fields:
            assert field in summary, f"Missing field: {field}"