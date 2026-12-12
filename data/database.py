"""Database module for persistent research and trading storage using SQLite."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional, List, Dict, Union

import structlog

logger = structlog.get_logger(__name__)


class TradingDatabase:
    """SQLite database for persistent storage of trading entities."""

    def __init__(self, db_path: Path | str = "data/journal/trades.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None

    @property
    def conn(self) -> sqlite3.Connection:
        """Lazy connection initialization."""
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
            self._create_tables()
        return self._conn

    def _convert_param(self, p: Any) -> Any:
        """Convert Python types to SQLite-compatible types."""
        if isinstance(p, Decimal):
            return str(p)
        if isinstance(p, date):
            return p.isoformat()
        if isinstance(p, datetime):
            return p.isoformat()
        return p

    def _execute(self, sql: str, params: Optional[list] = None) -> sqlite3.Cursor:
        """Execute SQL statement with type conversion."""
        # Convert params for SQLite compatibility
        converted_params = [self._convert_param(p) for p in (params or [])]
        cursor = self.conn.cursor()
        if converted_params:
            cursor.execute(sql, converted_params)
        else:
            cursor.execute(sql)
        return cursor

    def _create_tables(self) -> None:
        """Create all schema tables if they don't exist."""
        tables = {

            "portfolios": """
                CREATE TABLE IF NOT EXISTS portfolios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    initial_capital DECIMAL(16, 2) NOT NULL DEFAULT 500000.00,
                    currency TEXT NOT NULL DEFAULT 'INR',
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """,

            "portfolio_snapshots": """
                CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    portfolio_id INTEGER NOT NULL,
                    snapshot_date DATE NOT NULL,
                    capital DECIMAL(16, 2) NOT NULL,
                    risk_exposure DECIMAL(16, 2) NOT NULL DEFAULT 0.00,
                    open_positions INTEGER NOT NULL DEFAULT 0,
                    gross_exposure DECIMAL(16, 2) NOT NULL DEFAULT 0.00,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(portfolio_id, snapshot_date),
                    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id) ON DELETE CASCADE
                )
            """,

            "orders": """
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    portfolio_id INTEGER,
                    order_id TEXT UNIQUE,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL CHECK (direction IN ('LONG', 'SHORT')),
                    order_type TEXT NOT NULL DEFAULT 'MARKET',
                    quantity INTEGER NOT NULL,
                    price DECIMAL(16, 2),
                    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'FILLED', 'CANCELLED', 'REJECTED')),
                    filled_price DECIMAL(16, 2),
                    filled_quantity INTEGER DEFAULT 0,
                    commission DECIMAL(16, 2) DEFAULT 0.00,
                    stop_price DECIMAL(16, 2),
                    target_price DECIMAL(16, 2),
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    filled_at TIMESTAMP,
                    reason TEXT
                )
            """,

            "executions": """
                CREATE TABLE IF NOT EXISTS executions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id TEXT NOT NULL,
                    portfolio_id INTEGER,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL CHECK (direction IN ('LONG', 'SHORT')),
                    quantity INTEGER NOT NULL,
                    fill_price DECIMAL(16, 2) NOT NULL,
                    commission DECIMAL(16, 2) DEFAULT 0.00,
                    fees DECIMAL(16, 2) DEFAULT 0.00,
                    pnl DECIMAL(16, 2) DEFAULT 0.00,
                    pnl_pct DECIMAL(16, 2) DEFAULT 0.00,
                    strategy_version TEXT,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE CASCADE,
                    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id) ON DELETE CASCADE
                )
            """,

            "positions": """
                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    portfolio_id INTEGER,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL CHECK (direction IN ('LONG', 'SHORT')),
                    entry_price DECIMAL(16, 2) NOT NULL,
                    entry_price_decimal TEXT NOT NULL,
                    entry_date DATE NOT NULL,
                    quantity INTEGER NOT NULL,
                    cost_basis DECIMAL(16, 2) NOT NULL,
                    stop_price DECIMAL(16, 2),
                    target_price DECIMAL(16, 2),
                    current_price DECIMAL(16, 2),
                    unrealized_pnl DECIMAL(16, 2) DEFAULT 0.00,
                    unrealized_pnl_pct DECIMAL(16, 2) DEFAULT 0.00,
                    days_held INTEGER DEFAULT 0,
                    max_holding_days INTEGER,
                    pattern TEXT,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(portfolio_id, symbol, direction),
                    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id) ON DELETE CASCADE
                )
            """,

            "transactions": """
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    position_id INTEGER,
                    order_id TEXT,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL CHECK (direction IN ('LONG', 'SHORT')),
                    transaction_type TEXT NOT NULL CHECK (transaction_type IN ('OPEN', 'CLOSE', 'ADJUST')),
                    quantity INTEGER NOT NULL,
                    price DECIMAL(16, 2) NOT NULL,
                    price_decimal TEXT NOT NULL,
                    commission DECIMAL(16, 2) DEFAULT 0.00,
                    pnl DECIMAL(16, 2) DEFAULT 0.00,
                    pnl_pct DECIMAL(16, 2) DEFAULT 0.00,
                    timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    reason TEXT,
                    FOREIGN KEY (position_id) REFERENCES positions(id) ON DELETE CASCADE,
                    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE SET NULL
                )
            """,

            "daily_equity": """
                CREATE TABLE IF NOT EXISTS daily_equity (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    portfolio_id INTEGER,
                    equity_date DATE NOT NULL,
                    start_capital DECIMAL(16, 2) NOT NULL,
                    end_capital DECIMAL(16, 2) NOT NULL,
                    daily_pnl DECIMAL(16, 2) NOT NULL DEFAULT 0.00,
                    daily_pnl_pct DECIMAL(16, 2) DEFAULT 0.00,
                    num_trades INTEGER DEFAULT 0,
                    max_drawdown DECIMAL(16, 2) DEFAULT 0.00,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(portfolio_id, equity_date),
                    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id) ON DELETE CASCADE
                )
            """,

            "trading_runs": """
                CREATE TABLE IF NOT EXISTS trading_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    portfolio_id INTEGER,
                    run_date DATE NOT NULL,
                    status TEXT NOT NULL DEFAULT 'COMPLETED' CHECK (status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')),
                    start_time TIMESTAMP,
                    end_time TIMESTAMP,
                    total_orders INTEGER DEFAULT 0,
                    filled_orders INTEGER DEFAULT 0,
                    total_pnl DECIMAL(16, 2) DEFAULT 0.00,
                    notes TEXT,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id) ON DELETE CASCADE
                )
            """,

            "scan_results": """
                CREATE TABLE IF NOT EXISTS scan_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    portfolio_id INTEGER,
                    scan_date DATE NOT NULL,
                    symbols_scanned INTEGER DEFAULT 0,
                    signals_generated INTEGER DEFAULT 0,
                    signals_filtered INTEGER DEFAULT 0,
                    best_signal_symbol TEXT,
                    best_signal_score DECIMAL(16, 2) DEFAULT 0.00,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id) ON DELETE CASCADE
                )
            """,

            "signal_evaluations": """
                CREATE TABLE IF NOT EXISTS signal_evaluations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    portfolio_id INTEGER,
                    symbol TEXT NOT NULL,
                    signal_type TEXT NOT NULL CHECK (signal_type IN ('BUY', 'SELL', 'HOLD')),
                    score DECIMAL(16, 2) NOT NULL,
                    qualified INTEGER DEFAULT 0,
                    qualification_details TEXT,
                    strategy_version TEXT,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id) ON DELETE CASCADE
                )
            """,

            "strategy_versions": """
                CREATE TABLE IF NOT EXISTS strategy_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version TEXT NOT NULL UNIQUE,
                    description TEXT,
                    source TEXT,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """,

            "experiment_definitions": """
                CREATE TABLE IF NOT EXISTS experiment_definitions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT,
                    portfolio_id INTEGER,
                    strategy_version TEXT,
                    is_isolated INTEGER DEFAULT 1,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id) ON DELETE SET NULL
                )
            """,

            "experiment_runs": """
                CREATE TABLE IF NOT EXISTS experiment_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    experiment_id INTEGER,
                    run_date DATE NOT NULL,
                    status TEXT NOT NULL DEFAULT 'RUNNING' CHECK (status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')),
                    start_capital DECIMAL(16, 2) NOT NULL,
                    end_capital DECIMAL(16, 2),
                    total_pnl DECIMAL(16, 2) DEFAULT 0.00,
                    total_pnl_pct DECIMAL(16, 2) DEFAULT 0.00,
                    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    completed_at TIMESTAMP,
                    notes TEXT,
                    FOREIGN KEY (experiment_id) REFERENCES experiment_definitions(id) ON DELETE CASCADE
                )
            """,

            "audit_events": """
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    entity_type TEXT NOT NULL,
                    entity_id INTEGER NOT NULL,
                    action TEXT NOT NULL CHECK (action IN ('CREATE', 'UPDATE', 'DELETE', 'APPROVE', 'REJECT')),
                    user_id TEXT,
                    old_values TEXT,
                    new_values TEXT,
                    timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    ip_address TEXT,
                    user_agent TEXT
                )
            """,
        }

        for table_name, sql in tables.items():
            try:
                self._execute(sql)
                logger.debug("Table created/verified", table=table_name)
            except sqlite3.OperationalError as e:
                logger.warning("Table creation error", table=table_name, error=str(e))

        self.conn.commit()
        logger.info("Database schema initialized", db_path=str(self.db_path))

    # Portfolio methods
    def create_portfolio(self, name: str, initial_capital: Decimal = Decimal("500000.00"), currency: str = "INR") -> int:
        """Create a new portfolio and return its ID."""
        cursor = self._execute(
            "INSERT INTO portfolios (name, initial_capital, currency) VALUES (?, ?, ?)",
            (name, str(initial_capital), currency),
        )
        portfolio_id = cursor.lastrowid
        self.conn.commit()
        logger.info("Portfolio created", portfolio_id=portfolio_id, name=name)
        return portfolio_id

    def get_portfolio(self, portfolio_id: int) -> Optional[Dict[str, Any]]:
        """Get portfolio by ID."""
        cursor = self._execute("SELECT * FROM portfolios WHERE id = ?", (portfolio_id,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return None

    def list_portfolios(self) -> List[Dict[str, Any]]:
        """List all portfolios."""
        cursor = self._execute("SELECT * FROM portfolios")
        return [dict(row) for row in cursor.fetchall()]

    # Portfolio snapshot methods
    def create_portfolio_snapshot(
        self,
        portfolio_id: int,
        snapshot_date: Union[date, str],
        capital: Decimal,
        risk_exposure: Decimal = Decimal("0.00"),
        open_positions: int = 0,
        gross_exposure: Decimal = Decimal("0.00"),
    ) -> int:
        """Create a portfolio snapshot."""
        if isinstance(snapshot_date, str):
            snapshot_date = date.fromisoformat(snapshot_date)
        cursor = self._execute(
            "INSERT INTO portfolio_snapshots (portfolio_id, snapshot_date, capital, risk_exposure, open_positions, gross_exposure) VALUES (?, ?, ?, ?, ?, ?)",
            (portfolio_id, snapshot_date, str(capital), str(risk_exposure), open_positions, str(gross_exposure)),
        )
        snapshot_id = cursor.lastrowid
        self.conn.commit()
        return snapshot_id

    def get_portfolio_snapshots(self, portfolio_id: int) -> List[Dict[str, Any]]:
        """Get all snapshots for a portfolio."""
        cursor = self._execute(
            "SELECT * FROM portfolio_snapshots WHERE portfolio_id = ? ORDER BY snapshot_date DESC",
            (portfolio_id,),
        )
        return [dict(row) for row in cursor.fetchall()]

    # Order methods
    def create_order(
        self,
        portfolio_id: int,
        order_id: str,
        symbol: str,
        direction: str,
        order_type: str = "MARKET",
        quantity: int = 0,
        price: Optional[Decimal] = None,
        stop_price: Optional[Decimal] = None,
        target_price: Optional[Decimal] = None,
    ) -> Optional[int]:
        """Create a new order. Returns the database rowid."""
        try:
            from config import load_strategy
            risk = load_strategy().get("risk", {})
            entry = float(price or 0)
            stop = float(stop_price or 0)
            quantity = int(quantity)
            self.conn.execute("BEGIN IMMEDIATE")
            portfolio = self._execute("SELECT initial_capital FROM portfolios WHERE id = ?", (portfolio_id,)).fetchone()
            capital = float(portfolio["initial_capital"]) if portfolio else 0.0
            reasons = []
            if capital <= 0:
                reasons.append("portfolio has no positive initial capital")
            existing_positions = self._execute(
                "SELECT symbol, direction, entry_price, stop_price, quantity FROM positions WHERE portfolio_id = ?",
                (portfolio_id,),
            ).fetchall()
            pending_orders = self._execute(
                "SELECT symbol, direction, price AS entry, stop_price AS stop_price, quantity FROM orders WHERE portfolio_id = ? AND status = 'PENDING'",
                (portfolio_id,),
            ).fetchall()
            current = [{"symbol": r["symbol"], "direction": r["direction"],
                        "entry": float(r["entry_price"] if "entry_price" in r.keys() else r["entry"] or 0),
                        "stop": float(r["stop_price"] or 0), "quantity": int(r["quantity"])}
                       for r in [*existing_positions, *pending_orders]]
            if any(r["symbol"] == symbol for r in current):
                reasons.append("symbol already has an open position or pending order")
            if capital > 0 and abs(entry - stop) * quantity > capital * float(risk.get("max_risk_per_trade_pct", .5)) / 100:
                reasons.append(f"risk per trade exceeds {float(risk.get('max_risk_per_trade_pct', .5)):.2f}%")
            notional = abs(entry) * quantity
            if capital > 0 and notional > capital * float(risk.get("max_position_pct", 10)) / 100:
                reasons.append(f"position size exceeds {float(risk.get('max_position_pct', 10)):.2f}%")
            if len(current) + 1 > int(risk.get("max_open_positions", 5)):
                reasons.append(f"open positions exceed limit {int(risk.get('max_open_positions', 5))}")
            gross = sum(abs(r["entry"] * r["quantity"]) for r in current) + notional
            if capital > 0 and gross > capital * float(risk.get("max_gross_exposure_pct", 100)) / 100:
                reasons.append(f"gross exposure exceeds {float(risk.get('max_gross_exposure_pct', 100)):.2f}%")
            short_exposure = sum(abs(r["entry"] * r["quantity"]) for r in current if r["direction"] == "SHORT")
            if direction == "SHORT":
                short_exposure += notional
            if capital > 0 and short_exposure > capital * float(risk.get("max_short_exposure_pct", 50)) / 100:
                reasons.append(f"short exposure exceeds {float(risk.get('max_short_exposure_pct', 50)):.2f}%")
            cursor = self._execute(
                """INSERT INTO orders 
                   (portfolio_id, order_id, symbol, direction, order_type, quantity, price, stop_price, target_price, status, reason)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    portfolio_id,
                    order_id,
                    symbol,
                    direction,
                    order_type,
                    quantity,
                    str(price) if price else None,
                    str(stop_price) if stop_price else None,
                    str(target_price) if target_price else None,
                    "REJECTED" if reasons else "PENDING",
                    "; ".join(reasons) if reasons else None,
                ),
            )
            order_rowid = cursor.lastrowid
            self.conn.commit()
            logger.info(
                "Order rejected" if reasons else "Order created",
                order_rowid=order_rowid,
                order_id=order_id,
                symbol=symbol,
                direction=direction,
            )
            return order_rowid
        except sqlite3.IntegrityError as e:
            self.conn.rollback()
            logger.warning("Order creation failed - duplicate order_id", order_id=order_id, error=str(e))
            return None

    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Get order by order_id."""
        cursor = self._execute("SELECT * FROM orders WHERE order_id = ?", (order_id,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return None

    def update_order_status(
        self,
        order_id: str,
        status: str,
        filled_price: Optional[Decimal] = None,
        filled_quantity: int = 0,
        reason: Optional[str] = None,
    ) -> bool:
        """Update order status."""
        updates = ["status = ?", "filled_at = CURRENT_TIMESTAMP"]
        params = [status]

        if filled_price is not None:
            updates.append("filled_price = ?")
            params.append(str(filled_price))

        if reason:
            updates.append("reason = ?")
            params.append(reason)

        params.append(order_id)
        sql = f"UPDATE orders SET {', '.join(updates)} WHERE order_id = ?"
        cursor = self._execute(sql, params)
        self.conn.commit()
        return cursor.rowcount > 0

    # Execution methods
    def create_execution(
        self,
        order_id: str,
        portfolio_id: int,
        symbol: str,
        direction: str,
        quantity: int,
        fill_price: Decimal,
        commission: Decimal = Decimal("0.00"),
        fees: Decimal = Decimal("0.00"),
        pnl: Decimal = Decimal("0.00"),
        pnl_pct: Decimal = Decimal("0.00"),
        strategy_version: Optional[str] = None,
    ) -> Optional[int]:
        """Create an execution record."""
        try:
            cursor = self._execute(
                """INSERT INTO executions 
                   (order_id, portfolio_id, symbol, direction, quantity, fill_price, commission, fees, pnl, pnl_pct, strategy_version) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    order_id,
                    portfolio_id,
                    symbol,
                    direction,
                    quantity,
                    str(fill_price),
                    str(commission),
                    str(fees),
                    str(pnl),
                    str(pnl_pct),
                    strategy_version,
                ),
            )
            execution_id = cursor.lastrowid
            self.conn.commit()
            return execution_id
        except sqlite3.Error as e:
            logger.error("Execution creation failed", error=str(e))
            return None

    # Position methods
    def create_position(
        self,
        portfolio_id: int,
        symbol: str,
        direction: str,
        entry_price: Decimal,
        entry_price_decimal: str,
        quantity: int,
        cost_basis: Decimal,
        stop_price: Optional[Decimal] = None,
        target_price: Optional[Decimal] = None,
        current_price: Optional[Decimal] = None,
        max_holding_days: Optional[int] = None,
        pattern: Optional[str] = None,
    ) -> Optional[int]:
        """Create or update a position."""
        try:
            cursor = self._execute(
                """INSERT INTO positions 
                   (portfolio_id, symbol, direction, entry_price, entry_price_decimal, entry_date, quantity, cost_basis, stop_price, target_price, current_price, days_held, max_holding_days, pattern, created_at, updated_at) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""",
                (
                    portfolio_id,
                    symbol,
                    direction,
                    str(entry_price),
                    entry_price_decimal,
                    date.today().isoformat(),
                    quantity,
                    str(cost_basis),
                    str(stop_price) if stop_price else None,
                    str(target_price) if target_price else None,
                    str(current_price) if current_price else None,
                    0,  # days_held
                    max_holding_days,
                    pattern,
                ),
            )
            position_id = cursor.lastrowid
            self.conn.commit()
            return position_id
        except sqlite3.IntegrityError:
            # Position already exists - update it
            return self.update_position(
                portfolio_id, symbol, direction, entry_price, entry_price_decimal, quantity, cost_basis
            )

    def update_position(
        self,
        portfolio_id: int,
        symbol: str,
        direction: str,
        current_price: Optional[Decimal] = None,
        unrealized_pnl: Optional[Decimal] = None,
        unrealized_pnl_pct: Optional[Decimal] = None,
        days_held: Optional[int] = None,
    ) -> bool:
        """Update position PNL and days held."""
        updates = []
        params = []

        if current_price is not None:
            updates.append("current_price = ?")
            params.append(str(current_price))

        if unrealized_pnl is not None:
            updates.append("unrealized_pnl = ?")
            params.append(str(unrealized_pnl))

        if unrealized_pnl_pct is not None:
            updates.append("unrealized_pnl_pct = ?")
            params.append(str(unrealized_pnl_pct))

        # Always update updated_at
        updates.append("updated_at = CURRENT_TIMESTAMP")

        if not updates:
            return False

        params.append(portfolio_id)
        params.append(symbol)
        params.append(direction)

        sql = f"""UPDATE positions SET {', '.join(updates)} WHERE portfolio_id = ? AND symbol = ? AND direction = ?"""
        cursor = self._execute(sql, params)
        self.conn.commit()
        return cursor.rowcount > 0

    # Transaction methods
    def create_transaction(
        self,
        position_id: int,
        order_id: Optional[str],
        symbol: str,
        direction: str,
        transaction_type: str,
        quantity: int,
        price: Decimal,
        price_decimal: str,
        commission: Decimal = Decimal("0.00"),
        pnl: Decimal = Decimal("0.00"),
        pnl_pct: Decimal = Decimal("0.00"),
        reason: Optional[str] = None,
    ) -> int:
        """Create a transaction record."""
        cursor = self._execute(
            """INSERT INTO transactions 
               (position_id, order_id, symbol, direction, transaction_type, quantity, price, price_decimal, commission, pnl, pnl_pct, reason, timestamp) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (
                position_id,
                order_id,
                symbol,
                direction,
                transaction_type,
                quantity,
                str(price),
                price_decimal,
                str(commission),
                str(pnl),
                str(pnl_pct),
                reason,
            ),
        )
        transaction_id = cursor.lastrowid
        self.conn.commit()
        return transaction_id

    # Daily equity methods
    def create_daily_equity(
        self,
        portfolio_id: int,
        equity_date: Union[date, str],
        start_capital: Decimal,
        end_capital: Decimal,
        daily_pnl: Decimal = Decimal("0.00"),
        daily_pnl_pct: Decimal = Decimal("0.00"),
        num_trades: int = 0,
        max_drawdown: Decimal = Decimal("0.00"),
    ) -> int:
        """Create daily equity record."""
        if isinstance(equity_date, str):
            equity_date = date.fromisoformat(equity_date)
        cursor = self._execute(
            """INSERT INTO daily_equity 
               (portfolio_id, equity_date, start_capital, end_capital, daily_pnl, daily_pnl_pct, num_trades, max_drawdown, created_at) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (
                portfolio_id,
                equity_date,
                str(start_capital),
                str(end_capital),
                str(daily_pnl),
                str(daily_pnl_pct),
                num_trades,
                str(max_drawdown),
            ),
        )
        record_id = cursor.lastrowid
        self.conn.commit()
        return record_id

    def get_daily_equity(self, portfolio_id: int, equity_date: Union[date, str]) -> Optional[Dict[str, Any]]:
        """Get daily equity for a specific date."""
        if isinstance(equity_date, str):
            equity_date = date.fromisoformat(equity_date)
        cursor = self._execute(
            "SELECT * FROM daily_equity WHERE portfolio_id = ? AND equity_date = ?",
            (portfolio_id, equity_date),
        )
        row = cursor.fetchone()
        if row:
            return dict(row)
        return None

    # Trading run methods
    def create_trading_run(
        self,
        portfolio_id: int,
        run_date: Union[date, str],
        status: str = "QUEUED",
        notes: Optional[str] = None,
    ) -> int:
        """Create a trading run record."""
        if isinstance(run_date, str):
            run_date = date.fromisoformat(run_date)
        cursor = self._execute(
            """INSERT INTO trading_runs 
               (portfolio_id, run_date, status, start_time, notes, created_at) 
               VALUES (?, ?, ?, CURRENT_TIMESTAMP, ?, CURRENT_TIMESTAMP)""",
            (portfolio_id, run_date, status, notes),
        )
        run_id = cursor.lastrowid
        self.conn.commit()
        return run_id

    def update_trading_run(
        self,
        run_id: int,
        end_time: Optional[datetime] = None,
        status: Optional[str] = None,
        total_orders: int = 0,
        filled_orders: int = 0,
        total_pnl: Decimal = Decimal("0.00"),
    ) -> bool:
        """Update a trading run."""
        updates = []
        params = []

        if end_time is not None:
            updates.append("end_time = ?")
            params.append(end_time)

        if status is not None:
            updates.append("status = ?")
            params.append(status)

        updates.append("filled_orders = ?")
        params.append(filled_orders)

        updates.append("total_orders = ?")
        params.append(total_orders)

        updates.append("total_pnl = ?")
        params.append(str(total_pnl))

        params.append(run_id)

        sql = f"""UPDATE trading_runs SET {', '.join(updates)} WHERE id = ?"""
        cursor = self._execute(sql, params)
        self.conn.commit()
        return cursor.rowcount > 0

    # Scan result methods
    def create_scan_result(
        self,
        portfolio_id: int,
        scan_date: Union[date, str],
        symbols_scanned: int = 0,
        signals_generated: int = 0,
        signals_filtered: int = 0,
        best_signal_symbol: Optional[str] = None,
        best_signal_score: Decimal = Decimal("0.00"),
    ) -> int:
        """Create a scan result record."""
        if isinstance(scan_date, str):
            scan_date = date.fromisoformat(scan_date)
        cursor = self._execute(
            """INSERT INTO scan_results 
               (portfolio_id, scan_date, symbols_scanned, signals_generated, signals_filtered, best_signal_symbol, best_signal_score, created_at) 
               VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (
                portfolio_id,
                scan_date,
                symbols_scanned,
                signals_generated,
                signals_filtered,
                best_signal_symbol,
                str(best_signal_score),
            ),
        )
        result_id = cursor.lastrowid
        self.conn.commit()
        return result_id

    # Signal evaluation methods
    def create_signal_evaluation(
        self,
        portfolio_id: int,
        symbol: str,
        signal_type: str,
        score: Decimal,
        qualified: int = 0,
        qualification_details: Optional[str] = None,
        strategy_version: Optional[str] = None,
    ) -> int:
        """Create a signal evaluation."""
        cursor = self._execute(
            """INSERT INTO signal_evaluations 
               (portfolio_id, symbol, signal_type, score, qualified, qualification_details, strategy_version, created_at) 
               VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (
                portfolio_id,
                symbol,
                signal_type,
                str(score),
                qualified,
                qualification_details,
                strategy_version,
            ),
        )
        eval_id = cursor.lastrowid
        self.conn.commit()
        return eval_id

    # Strategy version methods
    def create_strategy_version(self, version: str, description: str = "", source: str = "") -> int:
        """Create a strategy version record."""
        cursor = self._execute(
            """INSERT INTO strategy_versions (version, description, source, created_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)""",
            (version, description, source),
        )
        version_id = cursor.lastrowid
        self.conn.commit()
        return version_id

    def get_strategy_version(self, version: str) -> Optional[Dict[str, Any]]:
        """Get strategy version by version string."""
        cursor = self._execute("SELECT * FROM strategy_versions WHERE version = ?", (version,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return None

    # Experiment definition methods
    def create_experiment_definition(
        self,
        name: str,
        description: str,
        portfolio_id: int,
        strategy_version: str,
        is_isolated: int = 1,
    ) -> int:
        """Create an experiment definition."""
        cursor = self._execute(
            """INSERT INTO experiment_definitions (name, description, portfolio_id, strategy_version, is_isolated, created_at) VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
            (name, description, portfolio_id, strategy_version, is_isolated),
        )
        exp_id = cursor.lastrowid
        self.conn.commit()
        return exp_id

    # Experiment run methods
    def create_experiment_run(
        self,
        experiment_id: int,
        run_date: Union[date, str],
        start_capital: Decimal,
        status: str = "RUNNING",
        notes: Optional[str] = None,
    ) -> int:
        """Create an experiment run record."""
        if isinstance(run_date, str):
            run_date = date.fromisoformat(run_date)
        cursor = self._execute(
            """INSERT INTO experiment_runs (experiment_id, run_date, status, start_capital, started_at, notes) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, ?)""",
            (experiment_id, run_date, status, start_capital, notes),
        )
        run_id = cursor.lastrowid
        self.conn.commit()
        return run_id

    def update_experiment_run(
        self,
        run_id: int,
        end_capital: Decimal,
        end_date: Union[date, str],
        total_pnl: Decimal = Decimal("0.00"),
        total_pnl_pct: Decimal = Decimal("0.00"),
        status: str = "COMPLETED",
        notes: Optional[str] = None,
    ) -> bool:
        """Update an experiment run."""
        if isinstance(end_date, str):
            end_date = date.fromisoformat(end_date)
        cursor = self._execute(
            """UPDATE experiment_runs SET end_capital = ?, end_date = ?, total_pnl = ?, total_pnl_pct = ?, status = ?, completed_at = CURRENT_TIMESTAMP, notes = ? WHERE id = ?""",
            (str(end_capital), end_date, str(total_pnl), str(total_pnl_pct), status, notes, run_id),
        )
        self.conn.commit()
        return cursor.rowcount > 0

    # Audit event methods
    def create_audit_event(
        self,
        entity_type: str,
        entity_id: int,
        action: str,
        user_id: Optional[str] = None,
        old_values: Optional[Dict] = None,
        new_values: Optional[Dict] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> int:
        """Create an audit event."""
        cursor = self._execute(
            """INSERT INTO audit_events (entity_type, entity_id, action, user_id, old_values, new_values, timestamp, ip_address, user_agent) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?)""",
            (entity_type, entity_id, action, user_id, 
             str(old_values) if old_values else None,
             str(new_values) if new_values else None,
             ip_address, user_agent),
        )
        event_id = cursor.lastrowid
        self.conn.commit()
        return event_id

    def list_audit_events(
        self,
        entity_type: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """List audit events."""
        if entity_type:
            cursor = self._execute(
                "SELECT * FROM audit_events WHERE entity_type = ? ORDER BY timestamp DESC LIMIT ?",
                (entity_type, limit),
            )
        else:
            cursor = self._execute(
                "SELECT * FROM audit_events ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            )
        return [dict(row) for row in cursor.fetchall()]

    # Close connection
    def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None
            logger.info("Database connection closed", db_path=str(self.db_path))
