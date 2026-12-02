"""Tests for portfolio performance metrics calculation."""

import pytest
import json
import csv
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import os

from data.db import (
    Database,
    PortfolioRepository,
    PortfolioSnapshotRepository,
    DailyEquityRepository,
)
from data.portfolio import PortfolioAccount
from data.performance import (
    PortfolioPerformanceCalculator,
    performance_report,
    _max_drawdown,
    _to_decimal,
)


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


def _create_portfolio(db):
    """Create a test portfolio in the database."""
    from data.db import get_db
    from data.portfolio import PortfolioRepository
    repo = PortfolioRepository(db)
    return repo.create(
        portfolio_id='test-portfolio',
        name='test-portfolio',
        type='main',
        initial_capital=Decimal('100000.00'),
        currency='USD'
    )


class TestPortfolioPerformanceCalculator:
    """Tests for PortfolioPerformanceCalculator class."""

    def test_initialization(self, clean_db):
        """Test calculator initialization."""
        calc = PortfolioPerformanceCalculator('test-portfolio')
        assert calc.portfolio_id == 'test-portfolio'
        assert calc.db is not None

    def test_from_account_core_metrics(self, clean_db):
        """Test that core metrics are extracted correctly from PortfolioAccount."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        # Ensure equity is calculated
        account.calculate_total_equity()
        
        core = calc.from_account(account)
        
        assert core['portfolio_id'] == 'test-portfolio'
        assert core['initial_capital'] == Decimal('100000.00')
        assert core['cash'] == Decimal('100000.00')
        assert core['long_mv'] == Decimal('0.00')
        assert core['short_liability'] == Decimal('0.00')
        assert core['total_equity'] == Decimal('100000.00')
        assert core['realized_pnl'] == Decimal('0.00')
        assert core['unrealized_pnl'] == Decimal('0.00')
        assert core['transaction_costs'] == Decimal('0.00')
        assert core['borrowing_costs'] == Decimal('0.00')
        assert core['gross_exposure'] == Decimal('0.00')
        assert core['net_exposure'] == Decimal('0.00')
        assert 'snapshot_date' in core

    def test_daily_returns_empty_curve(self, clean_db):
        """Test daily returns with empty equity curve."""
        calc = PortfolioPerformanceCalculator('test-portfolio')
        daily = calc.daily_returns()
        assert daily == []

    def test_daily_returns_single_point(self, clean_db):
        """Test daily returns with single equity point."""
        _create_portfolio(clean_db)
        calc = PortfolioPerformanceCalculator('test-portfolio')
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        
        daily = calc.daily_returns()
        assert daily == []  # Should be empty with single point

    def test_daily_returns_multiple_points(self, clean_db):
        """Test daily returns calculation with multiple equity points."""
        _create_portfolio(clean_db)
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        # Add historical equity data
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 2), Decimal('102000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 3), Decimal('99500.00'))
        
        daily = calc.daily_returns()
        
        # Should have 2 entries (1->2, 2->3)
        assert len(daily) == 2
        # First day return: (102000 - 100000) / 100000 = 2%
        assert daily[0]['daily_return_pct'] == Decimal('2.0000')
        # Second day return: (99500 - 102000) / 102000 = -2.45%
        assert daily[1]['daily_return_pct'] == Decimal('-2.4510')

    def test_cumulative_returns(self, clean_db):
        """Test cumulative returns calculation."""
        _create_portfolio(clean_db)
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        # Add historical equity data
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 2), Decimal('110000.00'))
        
        cumulative = calc.cumulative_returns()
        
        # (110000 - 100000) / 100000 = 10%
        assert cumulative == Decimal('10.0000')

    def test_cagr_calculation(self, clean_db):
        """Test CAGR calculation."""
        _create_portfolio(clean_db)
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        # Two years of data (2024-01-01 to 2026-01-01)
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2025, 1, 1), Decimal('121000.00'))
        daily_repo.record('test-portfolio', date(2026, 1, 1), Decimal('146410.00'))
        
        cagr = calc.cagr()
        
        # Allow small difference due to exact date calculation
        assert abs(cagr - Decimal('21.0000')) <= Decimal('0.1')

    def test_cagr_single_year(self, clean_db):
        """Test CAGR with single year of data."""
        _create_portfolio(clean_db)
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2024, 12, 31), Decimal('120000.00'))
        
        cagr = calc.cagr()
        
        # ~20% annual return (as percentage points)
        assert cagr > Decimal('19.00')
        assert cagr < Decimal('21.00')

    def test_max_drawdown_basic(self, clean_db):
        """Test maximum drawdown calculation."""
        _create_portfolio(clean_db)
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 2), Decimal('110000.00'))  # peak
        daily_repo.record('test-portfolio', date(2024, 1, 3), Decimal('95000.00'))  # trough
        daily_repo.record('test-portfolio', date(2024, 1, 4), Decimal('100000.00'))  # recovery
        
        dd = calc.max_drawdown()
        
        # Max drawdown = (110000 - 95000) / 110000 = 13.6364%
        expected_dd = ((Decimal('110000.00') - Decimal('95000.00')) / Decimal('110000.00')).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)
        assert dd['max_drawdown'] == expected_dd

    def test_max_drawdown_no_drawdown(self, clean_db):
        """Test maximum drawdown with monotonically increasing equity."""
        _create_portfolio(clean_db)
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 2), Decimal('105000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 3), Decimal('110000.00'))
        
        dd = calc.max_drawdown()
        
        assert dd['max_drawdown'] == Decimal('0.0000')

    def test_reconcile_success(self, clean_db):
        """Test reconciliation when equity components are correct."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        account.calculate_total_equity()
        
        calc = PortfolioPerformanceCalculator('test-portfolio')
        recon = calc.reconcile()
        
        assert recon['reconciled'] is True
        assert recon['equity_difference'] == Decimal('0.00')

    def test_reconcile_failure(self, clean_db):
        """Test reconciliation detects discrepancies."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        # Directly set total_equity to wrong value without calling calculate_total_equity
        account._total_equity = Decimal('999999.99')
        
        calc = PortfolioPerformanceCalculator('test-portfolio')
        recon = calc.reconcile()
    
        # Should detect that total_equity doesn't match expected
        assert recon['reconciled'] is False
        assert recon['equity_difference'] != Decimal('0.00')

    def test_to_json_basic(self, clean_db):
        """Test JSON export with basic metrics."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        json_data = calc.to_json(include_historical=False)
        
        assert json_data['portfolio_id'] == 'test-portfolio'
        assert json_data['initial_capital'] == 100000.0
        assert json_data['cash'] == 100000.0
        assert json_data['long_market_value'] == 0.0
        assert json_data['short_market_value'] == 0.0
        assert json_data['total_equity'] == 100000.0
        assert 'snapshot_date' in json_data

    def test_to_json_with_historical(self, clean_db):
        """Test JSON export with historical data."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 2), Decimal('102000.00'))
        
        calc = PortfolioPerformanceCalculator('test-portfolio')
        json_data = calc.to_json(include_historical=True)
        
        assert 'daily_returns' in json_data
        assert len(json_data['daily_returns']) == 1
        assert 'equity_curve_dates' in json_data
        assert len(json_data['equity_curve_dates']) == 2

    def test_to_csv_basic(self, clean_db):
        """Test CSV export with basic metrics."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        csv_data = calc.to_csv(include_historical=False)
        
        assert 'metric,value' in csv_data
        assert 'portfolio_id,test-portfolio' in csv_data
        assert 'initial_capital,100000.00' in csv_data

    def test_to_csv_with_historical(self, clean_db):
        """Test CSV export with historical data."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 2), Decimal('102000.00'))
        
        calc = PortfolioPerformanceCalculator('test-portfolio')
        csv_data = calc.to_csv(include_historical=True)
        
        assert 'historical_data' in csv_data
        assert '2024-01-01,100000.00' in csv_data
        assert '2024-01-02,102000.00' in csv_data


class TestPerformanceReport:
    """Tests for performance_report convenience function."""

    def test_performance_report_json(self, clean_db):
        """Test performance_report returns JSON."""
        report = performance_report('test-portfolio', include_historical=False, json_output=True)
        assert isinstance(report, dict)
        assert report['portfolio_id'] == 'test-portfolio'

    def test_performance_report_csv(self, clean_db):
        """Test performance_report returns CSV."""
        report = performance_report('test-portfolio', include_historical=False, json_output=False)
        assert isinstance(report, str)
        assert 'metric,value' in report


class TestEdgeCases:
    """Test edge cases and error conditions."""

    def test_zero_initial_capital(self, clean_db):
        """Test handling of zero initial capital."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('zero-cap', Decimal('0.00'), 'USD')
        calc = PortfolioPerformanceCalculator('zero-cap')
        
        daily = calc.daily_returns()
        assert daily == []
        
        cumulative = calc.cumulative_returns()
        assert cumulative == Decimal('0.00')

    def test_negative_equity(self, clean_db):
        """Test handling of negative equity (shouldn't happen but handle gracefully)."""
        _create_portfolio(clean_db)
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('-5000.00'))
        
        calc = PortfolioPerformanceCalculator('test-portfolio')
        daily = calc.daily_returns()
        # Should not crash
        assert isinstance(daily, list)

    def test_max_drawdown_helper_empty(self, clean_db):
        """Test _max_drawdown helper with empty list."""
        result = _max_drawdown([])
        assert result['max_drawdown'] == Decimal('0.00')
        assert result['peak_index'] is None
        assert result['trough_index'] is None

    def test_max_drawdown_helper_single(self, clean_db):
        """Test _max_drawdown helper with single value."""
        result = _max_drawdown([Decimal('100000.00')])
        assert result['max_drawdown'] == Decimal('0.00')

    def test_to_decimal_helper(self, clean_db):
        """Test _to_decimal helper function."""
        assert _to_decimal(None) == Decimal('0.00')
        assert _to_decimal(100) == Decimal('100.00')
        assert _to_decimal(Decimal('50.50')) == Decimal('50.50')
        assert _to_decimal(123.456) == Decimal('123.46')

    def test_long_short_position_valuation(self, clean_db):
        """Test that long positions add and short positions subtract from equity."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        # Long position: 50k
        account.update_long_market_value('RELIANCE', Decimal('50000.00'))
        
        # Short position: 30k (liability)
        account.update_short_market_value('TCS', Decimal('30000.00'))
        
        # Total equity = cash(100k) + long(50k) - short(30k) + unrealized(0) - costs(0)
        # = 120k
        expected_equity = Decimal('120000.00')
        
        calc = PortfolioPerformanceCalculator('test-portfolio')
        recon = calc.reconcile()
        
        # Should reconcile
        assert recon['reconciled'] is True
        assert recon['actual_total_equity'] == expected_equity


class TestHistoricalReporting:
    """Tests for historical reporting functionality."""

    def test_historical_with_date_filter(self, clean_db):
        """Test historical data filtering by date range."""
        _create_portfolio(clean_db)
        calc = PortfolioPerformanceCalculator('test-portfolio')
        
        # Add some data
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 2), Decimal('102000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 3), Decimal('101000.00'))
        
        # Get returns for subset of dates
        daily = calc.daily_returns(start_date=date(2024, 1, 2), end_date=date(2024, 1, 3))
        
        # Should only have 1 day of returns (Jan 2 -> Jan 3)
        assert len(daily) == 1
        assert daily[0]['date'] == '2024-01-03'

    def test_snapshot_date_tracking(self, clean_db):
        """Test that snapshot dates are tracked correctly."""
        _create_portfolio(clean_db)
        calc = PortfolioPerformanceCalculator('test-portfolio')
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        account.calculate_total_equity()
        
        core = calc.from_account(account)
        
        # Should have a snapshot date
        assert 'snapshot_date' in core
        assert core['snapshot_date'] is not None


class TestDecimalSafety:
    """Tests for Decimal safety and rounding."""

    def test_rounding_half_up(self, clean_db):
        """Test that ROUND_HALF_UP is applied correctly."""
        account = PortfolioAccount('test-portfolio', Decimal('100000.005'), 'USD')
        # Should round to 100000.01
        
        calc = PortfolioPerformanceCalculator('test-portfolio')
        core = calc.from_account(account)
        
        # Initial capital should be quantized properly
        assert core['initial_capital'] == Decimal('100000.01')

    def test_decimal_precision_maintained(self, clean_db):
        """Test that decimal precision is maintained in calculations."""
        _create_portfolio(clean_db)
        account = PortfolioAccount('test-portfolio', Decimal('100000.00'), 'USD')
        
        daily_repo = DailyEquityRepository(clean_db)
        daily_repo.record('test-portfolio', date(2024, 1, 1), Decimal('100000.00'))
        daily_repo.record('test-portfolio', date(2024, 1, 2), Decimal('102345.67'))
        
        calc = PortfolioPerformanceCalculator('test-portfolio')
        daily = calc.daily_returns()
        
        # Should preserve precision
        assert daily[0]['daily_return_pct'] == Decimal('2.3457')