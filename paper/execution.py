"""Deterministic simulated order execution engine for paper trading.

Supports both LONG and SHORT positions with configurable slippage,
transaction costs, order rejection, and missing data handling.
Orders execute at next-session-open after signal generation (EOD data).
All orders/executions are persisted with audit trail via the database layer.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import Enum
from decimal import Decimal
from typing import Any

import pandas as pd

from data.db import get_db, OrderRepository, ExecutionRepository, PositionRepository, PortfolioRepository, AuditEventRepository


class SlippageType(str, Enum):
    """Types of slippage calculation."""

    PERCENTAGE = "percentage"
    FIXED = "fixed"
    VOLATILITY_BASED = "volatility_based"


class OrderStatus(str, Enum):
    """Order execution status."""

    PENDING = "pending"
    FILLED = "filled"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ExecutionEngine:
    """Engine for deterministic simulated order execution in paper trading.

    Key features:
    - Deterministic execution at next session open
    - Configurable slippage models (percentage, fixed, volatility-based)
    - Transaction costs per trade
    - Order rejection handling
    - Missing data handling (leaves orders pending)
    - Gross P&L calculation for both long and short positions
    - Audit trail persistence via database
    """

    def __init__(
        self,
        slippage_type: str = SlippageType.PERCENTAGE,
        slippage_percent: float = 0.0,
        slippage_fixed: float = 0.0,
        transaction_cost_percent: float = 0.0,
        max_order_rejection: bool = False,
    ):
        """Initialize the execution engine.

        Args:
            slippage_type: Type of slippage calculation
            slippage_percent: Percentage slippage (for percentage type)
            slippage_fixed: Fixed slippage amount (for fixed type)
            transaction_cost_percent: Transaction cost percentage
            max_order_rejection: Whether to allow order rejection scenarios
        """
        self.slippage_type = slippage_type
        self.slippage_percent = slippage_percent
        self.slippage_fixed = slippage_fixed
        self.transaction_cost_percent = transaction_cost_percent
        self.max_order_rejection = max_order_rejection
        self.db = get_db()
        self.portfolio_repo = PortfolioRepository(self.db)
        self.order_repo = OrderRepository(self.db)
        self.execution_repo = ExecutionRepository(self.db)
        self.position_repo = PositionRepository(self.db)
        self.audit_repo = AuditEventRepository(self.db)

    def calculate_slippage(self, base_price: float, direction: str) -> float:
        """Calculate slippage-adjusted price based on direction and type.

        For LONG orders: slippage adds to the price (worse fill)
        For SHORT orders: slippage subtracts from the price (worse fill)

        Args:
            base_price: The base execution price
            direction: 'LONG' or 'SHORT'

        Returns:
            Adjusted price after slippage
        """
        if self.slippage_type == SlippageType.PERCENTAGE:
            slippage_amount = base_price * (self.slippage_percent / 100.0)
        elif self.slippage_type == SlippageType.FIXED:
            slippage_amount = self.slippage_fixed
        else:
            slippage_amount = 0.0

        if direction == "LONG":
            return base_price + slippage_amount
        else:  # SHORT
            return base_price - slippage_amount

    def calculate_transaction_cost(
        self, price: float, quantity: int, direction: str
    ) -> float:
        """Calculate transaction cost based on trade size.

        Args:
            price: Execution price
            quantity: Number of shares
            direction: 'LONG' or 'SHORT'

        Returns:
            Transaction cost amount
        """
        trade_cost = price * quantity * (self.transaction_cost_percent / 100.0)
        return trade_cost

    def execute_order(
        self,
        symbol: str,
        direction: str,
        entry_price: float,
        quantity: int,
        execution_date: date | None = None,
        order_id: str | None = None,
        stop: float | None = None,
        target: float | None = None,
        strategy_version: str = "1.0.0",
    ) -> dict[str, Any]:
        """Execute an order at next session open.

        This is the core method that handles:
        - Deterministic order execution at next session open
        - Slippage calculation
        - Transaction costs
        - Order persistence with audit trail
        - Missing data handling

        Args:
            symbol: Trading symbol
            direction: 'LONG' or 'SHORT'
            entry_price: Base entry price (will be adjusted for slippage)
            quantity: Number of shares
            execution_date: Date of execution (defaults to next session open)
            order_id: Existing order ID if this is a fill
            stop: Stop price for the position
            target: Target price for the position
            strategy_version: Strategy version for audit trail

        Returns:
            Execution result dictionary with fill details
        """
        if execution_date is None:
            execution_date = date.today()

        # Calculate slippage-adjusted price
        fill_price = self.calculate_slippage(entry_price, direction)

        # Calculate transaction costs
        tx_cost = self.calculate_transaction_cost(fill_price, quantity, direction)

        # Generate execution_id
        if order_id is None:
            order_id = str(uuid.uuid4())
        execution_id = order_id
        
        # Ensure portfolio exists
        portfolio_id = "paper_trading"
        existing = self.portfolio_repo.get(portfolio_id)
        if existing is None:
            self.portfolio_repo.create(
                portfolio_id=portfolio_id,
                name="Paper Trading",
                type="experimental",
                initial_capital=Decimal("500000.00"),
                currency="INR",
            )
        
        # Create order record first (needed for FK constraint on executions)
        self.order_repo.create(
            order_id=order_id,
            portfolio_id=portfolio_id,
            symbol=symbol,
            direction=direction,
            entry=entry_price,
            stop=stop or entry_price * 0.95,
            target=target or entry_price * 1.05,
            shares=quantity,
            rr=Decimal("2.0"),  # Default risk-reward ratio
            pattern="",
            scan_date=execution_date,
            strategy_version=strategy_version,
        )
        rejection = self.order_repo.rejection(order_id)
        if rejection:
            return {
                "order_id": order_id,
                "symbol": symbol,
                "direction": direction,
                "quantity": quantity,
                "status": OrderStatus.REJECTED.value,
                "reason": rejection["reason"],
            }

        # Create execution record
        execution = self.execution_repo.record(
            execution_id=execution_id,
            order_id=order_id,
            price=fill_price,
            quantity=quantity,
            execution_date=execution_date,
            cost=tx_cost,
        )

        # Calculate effective entry price (after costs)
        if direction == "LONG":
            effective_entry = fill_price + (tx_cost / quantity)
        else:  # SHORT
            effective_entry = fill_price - (tx_cost / quantity)

        # Create new position record
        position_id = str(uuid.uuid4())
        self.position_repo.open(
            position_id=position_id,
            portfolio_id=portfolio_id,
            order_id=order_id,
            symbol=symbol,
            direction=direction,
            entry_date=execution_date,
            entry_price=effective_entry,
            stop=Decimal(str(stop or entry_price * 0.95)),
            target=Decimal(str(target or entry_price * 1.05)),
            shares=quantity,
            max_holding_days=30,
        )

        # Record audit event
        self.audit_repo.record(
            event_type="order_execution",
            entity_type="execution",
            entity_id=execution_id,
            details=f"Order executed: {symbol} {direction} {quantity} shares at {fill_price:.2f} with ${tx_cost:.2f} costs",
        )

        return {
            "execution_id": execution_id,
            "order_id": order_id or execution_id,
            "position_id": position_id,
            "symbol": symbol,
            "direction": direction,
            "quantity": quantity,
            "fill_price": round(fill_price, 2),
            "effective_entry": round(effective_entry, 2),
            "transaction_cost": round(tx_cost, 2),
            "execution_date": execution_date.isoformat(),
            "status": OrderStatus.FILLED.value,
            "stop": stop,
            "target": target,
            "strategy_version": strategy_version,
        }

    def process_next_session_open(
        self,
        signals: list[dict[str, Any]],
        market_data: dict[str, pd.DataFrame] | None = None,
    ) -> list[dict[str, Any]]:
        """Process signals at next session open.

        This method handles the core requirement: signals generated after EOD data;
        new orders execute at next session open.

        Args:
            signals: List of signal dictionaries with symbol, direction, entry_price, quantity
            market_data: Optional market data dictionary {symbol: DataFrame} for gap-through-stop

        Returns:
            List of execution results
        """
        executions = []

        for signal in signals:
            symbol = signal.get("symbol")
            direction = signal.get("direction")
            entry_price = signal.get("entry_price", 0.0)
            quantity = signal.get("quantity", 1)

            if not symbol or not direction:
                continue

            # Get market data for this symbol if available
            fill_price = entry_price
            has_market_data = market_data and symbol in market_data

            if has_market_data:
                df = market_data[symbol]
                # Use the last close price as the session open price for next day
                last_close = df.iloc[-1]["close"]
                fill_price = last_close

            # Execute the order
            result = self.execute_order(
                symbol=symbol,
                direction=direction,
                entry_price=fill_price,
                quantity=quantity,
                execution_date=date.today(),
                strategy_version=signal.get("strategy_version", "1.0.0"),
            )
            executions.append(result)

        return executions

    def handle_order_rejection(
        self,
        order_id: str,
        reason: str,
    ) -> dict[str, Any]:
        """Handle order rejection scenarios.

        Args:
            order_id: The order ID to reject
            reason: Reason for rejection

        Returns:
            Rejection record
        """
        # Update order status to rejected
        self.order_repo.update_status(
            order_id=order_id,
            status=OrderStatus.REJECTED.value,
        )

        # Record execution as rejected (no fill)
        execution_result = {
            "execution_id": order_id,
            "order_id": order_id,
            "symbol": "",
            "direction": "",
            "quantity": 0,
            "fill_price": 0.0,
            "effective_entry": 0.0,
            "transaction_cost": 0.0,
            "execution_date": date.today().isoformat(),
            "status": OrderStatus.REJECTED.value,
            "reason": reason,
            "strategy_version": "1.0.0",
        }

        # Record audit event
        self.audit_repo.record(
            event_type="order_rejection",
            entity_type="order",
            entity_id=order_id,
            details=f"Order rejected: {reason}",
        )

        return execution_result

    def handle_missing_data(
        self,
        signal: dict[str, Any],
    ) -> dict[str, Any]:
        """Handle missing data scenarios.

        When market data is unavailable, the order remains pending
        rather than executing at an unknown price.

        Args:
            signal: Signal dictionary with order details

        Returns:
            Pending order record
        """
        # Create a pending execution record
        execution_id = str(uuid.uuid4())

        pending_result = {
            "execution_id": execution_id,
            "order_id": execution_id,
            "symbol": signal.get("symbol", ""),
            "direction": signal.get("direction", ""),
            "quantity": signal.get("quantity", 1),
            "fill_price": 0.0,
            "effective_entry": 0.0,
            "transaction_cost": 0.0,
            "execution_date": date.today().isoformat(),
            "status": OrderStatus.PENDING.value,
            "reason": "missing_data",
            "strategy_version": signal.get("strategy_version", "1.0.0"),
        }

        # Record audit event
        self.audit_repo.record(
            event_type="order_pending",
            entity_type="execution",
            entity_id=execution_id,
            details=f"Order pending due to missing market data for {signal.get('symbol', '')}",
        )

        return pending_result

    def calculate_pnl(
        self,
        direction: str,
        entry_price: float,
        exit_price: float,
        quantity: int,
        include_costs: bool = True,
    ) -> float:
        """Calculate gross P&L for a position.

        Short P&L = (Entry - Exit) * Q
        Long P&L = (Exit - Entry) * Q

        Args:
            direction: 'LONG' or 'SHORT'
            entry_price: Entry price
            exit_price: Exit price
            quantity: Number of shares
            include_costs: Whether to include transaction costs

        Returns:
            P&L amount (positive for profit, negative for loss)
        """
        # Gross P&L calculation
        if direction == "SHORT":
            gross_pnl = (entry_price - exit_price) * quantity
        else:  # LONG
            gross_pnl = (exit_price - entry_price) * quantity

        # Subtract transaction costs if requested
        if include_costs:
            # Round-trip costs (entry + exit costs)
            entry_cost = self.calculate_transaction_cost(
                entry_price, quantity, direction
            )
            exit_cost = self.calculate_transaction_cost(
                exit_price, quantity, direction
            )
            total_costs = entry_cost + exit_cost
            net_pnl = gross_pnl - total_costs
            return net_pnl

        return gross_pnl

    def close_position(
        self,
        position_id: str,
        exit_price: float,
        exit_date: date | None = None,
        exit_reason: str = "manual",
    ) -> dict[str, Any]:
        """Close an existing position.

        Handles both LONG and SHORT position closures with proper P&L calculation.

        Args:
            position_id: Position ID to close
            exit_price: Exit price
            exit_date: Exit date (defaults to today)
            exit_reason: Reason for closure (stop, target, manual, etc.)

        Returns:
            Closure result with P&L details
        """
        if exit_date is None:
            exit_date = date.today()

        # Get the position
        position = self.position_repo.get(position_id)
        if not position:
            raise ValueError(f"Position {position_id} not found")

        direction = position["direction"]
        entry_price = float(position["entry_price"])
        shares = int(position["shares"])

        # Calculate P&L
        pnl = self.calculate_pnl(
            direction=direction,
            entry_price=entry_price,
            exit_price=exit_price,
            quantity=shares,
            include_costs=True,
        )

        # Update position status
        closed_position = self.position_repo.close(
            position_id=position_id,
            exit_date=exit_date,
            exit_price=exit_price,
            exit_reason=exit_reason,
            realized_pnl=pnl,
        )

        # Record audit event
        self.audit_repo.record(
            event_type="position_closure",
            entity_type="position",
            entity_id=position_id,
            details=f"Position closed: {position['symbol']} {direction} P&L: ${pnl:.2f} ({exit_reason})",
        )

        return {
            "position_id": position_id,
            "symbol": position["symbol"],
            "direction": direction,
            "entry_price": entry_price,
            "exit_price": round(exit_price, 2),
            "shares": shares,
            "exit_date": exit_date.isoformat(),
            "exit_reason": exit_reason,
            "gross_pnl": round(pnl, 2),
            "net_pnl": round(pnl, 2),
        }

    def get_open_positions(self) -> list[dict[str, Any]]:
        """Get all open positions in the paper trading account.

        Returns:
            List of open position dictionaries
        """
        return self.position_repo.list(
            portfolio_id="paper_trading", status="open"
        )

    def get_execution_audit_trail(self, execution_id: str | None = None) -> list[dict[str, Any]]:
        """Get audit trail for executions.

        Args:
            execution_id: Specific execution ID, or None for all

        Returns:
            List of audit events
        """
        if execution_id:
            return self.db.list(
                entity_type="execution",
                event_type="order_execution",
            )
        return self.db.list(
            entity_type="execution",
            event_type="order_execution",
        )
