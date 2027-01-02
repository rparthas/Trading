"""Portfolio accounting engine with decimal-safe monetary ledger.

Manages portfolio state including:
- Initial capital and available cash
- Reserved cash for open positions
- Long and short market values
- Realized and unrealized P&L
- Transaction costs and borrowing costs
- Total equity, gross and net exposure
- Reconciliation after every transaction

All monetary values use Decimal to avoid floating-point errors.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, DefaultDict, Optional

from data.db import get_db, get_readonly_db, PortfolioRepository, PortfolioSnapshotRepository


CURRENCY_DECIMAL_PLACES = 2
QUANTITY_DECIMAL_PLACES = 0


class AccountingError(Exception):
    """Raised when accounting operations fail."""
    pass


class PortfolioAccount:
    """Decimal-safe portfolio accounting engine.
    
    Tracks all financial metrics for one or more portfolios with
    automatic reconciliation after every transaction.
    """
    
    def __init__(self, portfolio_id: str = "primary-paper", initial_capital: Decimal | None = None, currency: str = "INR", *, read_only: bool = False, db: Any = None):
        self.portfolio_id = portfolio_id
        self.currency = currency
        self._initial_capital_override = initial_capital
        self._read_only = read_only
        if db is not None:
            self.db = db
        elif read_only:
            # Read-only accounts must never fall back to a writable handle
            # that could create the database, initialize schema, seed a
            # portfolio, or persist snapshots.
            self.db = get_readonly_db()
        else:
            self.db = get_db()
        if not read_only:
            self.db.init_schema()
        
        # Initialize repositories
        self.portfolio_repo = PortfolioRepository(self.db)
        self.snapshot_repo = PortfolioSnapshotRepository(self.db)
        
        # Ensure portfolio exists (write-capable accounts only)
        if not read_only:
            self._ensure_portfolio_exists(initial_capital)
        
        # Load current state from database
        self._load_state()
    
    def _ensure_portfolio_exists(self, initial_capital: Decimal | None) -> None:
        """Ensure portfolio exists in database."""
        existing = self.portfolio_repo.get(self.portfolio_id)
        if not existing:
            # Use default if not provided
            if initial_capital is None:
                initial_capital = Decimal("500000.00")
            
            self.portfolio_repo.create(
                portfolio_id=self.portfolio_id,
                name=self.portfolio_id,
                type="main",  # Must be 'main' or 'experimental'
                initial_capital=str(initial_capital),
                currency=self.currency,
            )
    
    def _load_state(self) -> None:
        """Load portfolio state from database snapshots."""
        # Get latest snapshot
        snapshots = self.snapshot_repo.list(portfolio_id=self.portfolio_id)
        
        # Convert sqlite3.Row to dict for easier access
        snap_dicts = []
        for row in snapshots:
            d = dict(row)
            # Ensure snapshot_date is a date object
            if isinstance(d.get('snapshot_date'), str):
                try:
                    d['snapshot_date'] = date.fromisoformat(d['snapshot_date'])
                except ValueError:
                    d['snapshot_date'] = date.today()
            snap_dicts.append(d)
        
        # Get portfolio info for initial capital
        portfolio_info = self.portfolio_repo.get(self.portfolio_id)
        db_initial_capital = Decimal(str(portfolio_info['initial_capital'])).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP
        ) if portfolio_info else Decimal("500000.00")
        
        if snap_dicts:
            # Get the most recent snapshot
            latest = max(snap_dicts, key=lambda s: s.get('snapshot_date', date(1970, 1, 1)))
            self._cash = Decimal(str(latest.get('cash', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._long_market_value = Decimal(str(latest.get('long_market_value', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._short_market_value = Decimal(str(latest.get('short_market_value', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._realized_pnl = Decimal(str(latest.get('realized_pnl', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._unrealized_pnl = Decimal(str(latest.get('unrealized_pnl', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._transaction_costs = Decimal(str(latest.get('transaction_costs', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._borrowing_costs = Decimal(str(latest.get('borrowing_costs', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._total_equity = Decimal(str(latest.get('total_equity', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._gross_exposure = Decimal(str(latest.get('gross_exposure', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._net_exposure = Decimal(str(latest.get('net_exposure', '0'))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            self._snapshot_date = latest.get('snapshot_date', date.today())
            
            # Calculate available and reserved from cash
            self._available_cash = self._cash - self._reserved_cash if hasattr(self, '_reserved_cash') else self._cash
            self._reserved_cash = Decimal("0.00")
        else:
            # Initialize to defaults
            self._cash = Decimal("0.00")
            self._available_cash = Decimal("0.00")
            self._reserved_cash = Decimal("0.00")
            self._long_market_value = Decimal("0.00")
            self._short_market_value = Decimal("0.00")
            self._realized_pnl = Decimal("0.00")
            self._unrealized_pnl = Decimal("0.00")
            self._transaction_costs = Decimal("0.00")
            self._borrowing_costs = Decimal("0.00")
            self._total_equity = Decimal("0.00")
            self._gross_exposure = Decimal("0.00")
            self._net_exposure = Decimal("0.00")
            self._snapshot_date = date.today()
        
        # Initialize portfolio with capital if no snapshots exist
        if not snap_dicts:
            capital = db_initial_capital
            self._cash = capital
            self._available_cash = capital
            self._snapshot_date = date.today()
            self._save_snapshot()
    
    def _save_snapshot(self) -> None:
        """Save current state as a snapshot."""
        if getattr(self, "_read_only", False):
            return
        self.snapshot_repo.record(
            portfolio_id=self.portfolio_id,
            snapshot_date=self._snapshot_date,
            cash=self._cash,
            long_market_value=self._long_market_value,
            short_market_value=self._short_market_value,
            realized_pnl=self._realized_pnl,
            unrealized_pnl=self._unrealized_pnl,
            transaction_costs=self._transaction_costs,
            total_equity=self._total_equity,
            gross_exposure=self._gross_exposure,
            net_exposure=self._net_exposure,
        )
    
    # Property accessors
    
    @property
    def cash(self) -> Decimal:
        """Available cash balance."""
        return self._cash
    
    @property
    def available_cash(self) -> Decimal:
        """Cash available for new positions."""
        return self._available_cash
    
    @property
    def reserved_cash(self) -> Decimal:
        """Cash reserved for open positions."""
        return self._reserved_cash
    
    @property
    def long_market_value(self) -> Decimal:
        """Total market value of long positions."""
        return self._long_market_value
    
    @property
    def short_market_value(self) -> Decimal:
        """Total market value of short positions."""
        return self._short_market_value
    
    @property
    def realized_pnl(self) -> Decimal:
        """Realized P&L from closed positions."""
        return self._realized_pnl
    
    @property
    def unrealized_pnl(self) -> Decimal:
        """Unrealized P&L from open positions."""
        return self._unrealized_pnl
    
    @property
    def total_equity(self) -> Decimal:
        """Total portfolio equity."""
        return self._total_equity
    
    @property
    def gross_exposure(self) -> Decimal:
        """Gross exposure (absolute value of long + short)."""
        return self._gross_exposure
    
    @property
    def net_exposure(self) -> Decimal:
        """Net exposure (long - short)."""
        return self._net_exposure
    
    @property
    def initial_capital(self) -> Decimal:
        """Initial portfolio capital."""
        # Load from portfolio record
        portfolio = self.portfolio_repo.get(self.portfolio_id)
        if portfolio:
            capital = portfolio['initial_capital']
            if capital:
                return Decimal(str(capital)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        return Decimal("500000.00") if self.portfolio_id == "primary-paper" else Decimal("0.00")
    
    # Core accounting methods
    
    def add_cash(self, amount: Decimal, reason: str = "deposit") -> Decimal:
        """Add cash to the portfolio."""
        if amount <= 0:
            raise AccountingError("Cash amount must be positive")
        
        self._cash += amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self._available_cash += amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self._save_snapshot()
        return self._cash
    
    def reserve_cash(self, amount: Decimal, reason: str = "position") -> Decimal:
        """Reserve cash for an open position."""
        if amount <= 0:
            raise AccountingError("Reserve amount must be positive")
        if amount > self._available_cash:
            raise AccountingError(f"Insufficient available cash: {self._available_cash} vs requested {amount}")
        
        self._available_cash -= amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self._reserved_cash += amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self._save_snapshot()
        return self._reserved_cash
    
    def release_cash(self, amount: Decimal, reason: str = "closure") -> Decimal:
        """Release reserved cash from a closed position."""
        if amount <= 0:
            raise AccountingError("Release amount must be positive")
        if amount > self._reserved_cash:
            raise AccountingError(f"Insufficient reserved cash: {self._reserved_cash} vs requested {amount}")
        
        self._reserved_cash -= amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self._available_cash += amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self._save_snapshot()
        return self._available_cash
    
    def update_long_market_value(self, symbol: str, new_mv: Decimal) -> None:
        """Update long market value for a symbol.
        
        Note: This is a simplified approach. In production, would track per-symbol
        and update gross/net exposure accordingly.
        """
        # For now, just add to total long market value
        self._long_market_value = (self._long_market_value + new_mv).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        # Recalculate exposures
        self.update_gross_exposure()
        self.update_net_exposure()
        # Recalculate total equity
        self.calculate_total_equity()
    
    def update_short_market_value(self, symbol: str, new_mv: Decimal) -> None:
        """Update short market value for a symbol."""
        self._short_market_value = (self._short_market_value + new_mv).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        # Recalculate exposures
        self.update_gross_exposure()
        self.update_net_exposure()
        # Recalculate total equity
        self.calculate_total_equity()
    
    def realize_pnl(self, pnl: Decimal, is_short: bool = False) -> None:
        """Record realized P&L from a closed position."""
        if is_short:
            self._realized_pnl += pnl  # Short P&L already has sign
        else:
            self._realized_pnl += pnl  # Long P&L already has sign
        
        self._unrealized_pnl -= pnl  # Remove from unrealized
        self._total_equity += pnl
        self._save_snapshot()
    
    def update_unrealized_pnl(self, pnl: Decimal) -> None:
        """Update unrealized P&L for open positions."""
        self._unrealized_pnl = pnl.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self.calculate_total_equity()
    
    def calculate_total_equity(self, *, persist: bool = True) -> Decimal:
        """Recalculate total equity from components."""
        self._total_equity = (
            self._cash 
            + self._long_market_value 
            - self._short_market_value 
            + self._unrealized_pnl 
            - self._transaction_costs 
            - self._borrowing_costs
        ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if persist:
            self._save_snapshot()
        return self._total_equity
    
    def update_gross_exposure(self) -> Decimal:
        """Calculate and update gross exposure."""
        self._gross_exposure = (abs(self._long_market_value) + abs(self._short_market_value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self._save_snapshot()
        return self._gross_exposure
    
    def update_net_exposure(self) -> Decimal:
        """Calculate and update net exposure."""
        self._net_exposure = (self._long_market_value - self._short_market_value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self._save_snapshot()
        return self._net_exposure
    
    def borrow_cost(self, amount: Decimal, days: int, annual_rate: Decimal = Decimal("0.00")) -> Decimal:
        """Calculate and add borrowing costs for short positions."""
        if annual_rate <= 0:
            return Decimal("0.00")
        
        # Daily borrowing cost
        daily_rate = annual_rate / Decimal("365")
        cost = (amount * daily_rate * days).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        
        self._borrowing_costs += cost
        self._total_equity -= cost
        self._save_snapshot()
        return cost
    
    def add_transaction_cost(self, cost: Decimal) -> Decimal:
        """Add transaction costs."""
        self._transaction_costs += cost.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        self._total_equity -= cost
        self._save_snapshot()
        return self._transaction_costs
    
    def get_summary(self) -> dict[str, Decimal]:
        """Get portfolio summary as dictionary."""
        return {
            'portfolio_id': self.portfolio_id,
            'currency': self.currency,
            'initial_capital': self.initial_capital,
            'cash': self._cash,
            'available_cash': self._available_cash,
            'reserved_cash': self._reserved_cash,
            'long_market_value': self._long_market_value,
            'short_market_value': self._short_market_value,
            'realized_pnl': self._realized_pnl,
            'unrealized_pnl': self._unrealized_pnl,
            'total_equity': self._total_equity,
            'gross_exposure': self._gross_exposure,
            'net_exposure': self._net_exposure,
            'transaction_costs': self._transaction_costs,
            'borrowing_costs': self._borrowing_costs,
            'snapshot_date': self._snapshot_date,
        }
    
    def reconcile(self) -> dict[str, Any]:
        """Reconcile portfolio state after transactions.
        
        Returns reconciliation report with any discrepancies.
        """
        # Recalculate total equity
        expected_equity = (
            self._cash 
            + self._long_market_value 
            - self._short_market_value 
            + self._unrealized_pnl 
            - self._transaction_costs 
            - self._borrowing_costs
        ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        
        discrepancies = {}
        if self._total_equity != expected_equity:
            discrepancies['total_equity'] = {
                'expected': expected_equity,
                'actual': self._total_equity,
                'difference': (expected_equity - self._total_equity).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            }
        
        # Verify cash consistency
        expected_cash = self._cash
        if self._available_cash + self._reserved_cash != expected_cash:
            discrepancies['cash'] = {
                'expected': expected_cash,
                'actual_available': self._available_cash,
                'actual_reserved': self._reserved_cash,
                'difference': (expected_cash - self._available_cash - self._reserved_cash).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            }
        
        return {
            'portfolio_id': self.portfolio_id,
            'reconciled': len(discrepancies) == 0,
            'discrepancies': discrepancies,
            'timestamp': date.today().isoformat(),
        }