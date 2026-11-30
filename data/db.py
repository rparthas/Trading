"""SQLite database layer for persistent research and trading storage.

Entities:
- portfolios - Main and experimental portfolios
- portfolio_snapshots - Equity and position snapshots
- orders - Trade orders
- executions - Order executions/fills
- positions - Open and closed positions
- transactions - All financial transactions
- daily_equity - Daily equity curve
- trading_runs - Scan and analysis runs
- scan_results - Results from scanning
- signal_evaluations - Individual signal evaluations
- strategy_versions - Strategy version history
- experiment_definitions - Research experiment configs
- experiment_runs - Experiment execution records
- audit_events - All state changes for audit trail
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

DATABASE_PATH = Path(__file__).resolve().parent.parent / "data" / "db" / "trading.db"

# SQL schema for all entities
SCHEMA_SQL = """
-- Portfolios (main and experimental)
CREATE TABLE IF NOT EXISTS portfolios (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL CHECK(type IN ('main', 'experimental')),
    initial_capital DECIMAL NOT NULL,
    currency TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    version INTEGER NOT NULL DEFAULT 1
);

-- Portfolio snapshots (equity and position views)
CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    id TEXT PRIMARY KEY,
    portfolio_id TEXT NOT NULL REFERENCES portfolios(id),
    snapshot_date DATE NOT NULL,
    cash DECIMAL NOT NULL,
    long_market_value DECIMAL NOT NULL DEFAULT 0,
    short_market_value DECIMAL NOT NULL DEFAULT 0,
    realized_pnl DECIMAL NOT NULL DEFAULT 0,
    unrealized_pnl DECIMAL NOT NULL DEFAULT 0,
    transaction_costs DECIMAL NOT NULL DEFAULT 0,
    total_equity DECIMAL NOT NULL,
    gross_exposure DECIMAL NOT NULL DEFAULT 0,
    net_exposure DECIMAL NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(portfolio_id, snapshot_date)
);

-- Orders (trade entries)
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    portfolio_id TEXT NOT NULL REFERENCES portfolios(id),
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL CHECK(direction IN ('LONG', 'SHORT')),
    entry DECIMAL NOT NULL,
    stop DECIMAL NOT NULL,
    target DECIMAL NOT NULL,
    shares INTEGER NOT NULL,
    rr DECIMAL NOT NULL,
    pattern TEXT NOT NULL,
    scan_date DATE NOT NULL,
    order_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status TEXT NOT NULL CHECK(status IN ('pending', 'filled', 'rejected', 'cancelled')),
    fill_price DECIMAL,
    fill_date TIMESTAMP,
    strategy_version TEXT NOT NULL,
    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id)
);

-- Executions (actual fills)
CREATE TABLE IF NOT EXISTS executions (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    price DECIMAL NOT NULL,
    quantity INTEGER NOT NULL,
    execution_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cost DECIMAL NOT NULL DEFAULT 0,
    FOREIGN KEY (order_id) REFERENCES orders(id)
);

-- Positions (open and closed)
CREATE TABLE IF NOT EXISTS positions (
    id TEXT PRIMARY KEY,
    portfolio_id TEXT NOT NULL REFERENCES portfolios(id),
    order_id TEXT NOT NULL REFERENCES orders(id),
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL CHECK(direction IN ('LONG', 'SHORT')),
    entry_date DATE NOT NULL,
    exit_date DATE,
    entry_price DECIMAL NOT NULL,
    exit_price DECIMAL,
    shares INTEGER NOT NULL,
    stop DECIMAL NOT NULL,
    target DECIMAL NOT NULL,
    max_holding_days INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    closed_at TIMESTAMP,
    exit_reason TEXT,
    realized_pnl DECIMAL,
    unrealized_pnl DECIMAL,
    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id),
    FOREIGN KEY (order_id) REFERENCES orders(id)
);

-- Transactions (ledger entries)
CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    portfolio_id TEXT NOT NULL REFERENCES portfolios(id),
    transaction_date DATE NOT NULL,
    transaction_type TEXT NOT NULL CHECK(transaction_type IN ('ENTRY', 'EXIT', 'COST', 'CARRYING_COST')),
    symbol TEXT,
    amount DECIMAL NOT NULL,
    quantity INTEGER,
    order_id TEXT REFERENCES orders(id),
    position_id TEXT REFERENCES positions(id),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (portfolio_id) REFERENCES portfolios(id),
    FOREIGN KEY (order_id) REFERENCES orders(id),
    FOREIGN KEY (position_id) REFERENCES positions(id)
);

-- Daily equity curve
CREATE TABLE IF NOT EXISTS daily_equity (
    id TEXT PRIMARY KEY,
    portfolio_id TEXT NOT NULL REFERENCES portfolios(id),
    equity_date DATE NOT NULL,
    equity DECIMAL NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(portfolio_id, equity_date)
);

-- Trading runs (scan/analysis executions)
CREATE TABLE IF NOT EXISTS trading_runs (
    id TEXT PRIMARY KEY,
    run_date DATE NOT NULL,
    run_type TEXT NOT NULL CHECK(run_type IN ('scan', 'analysis', 'backtest')),
    strategy_version TEXT NOT NULL,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP,
    symbols_scanned INTEGER,
    signals_generated INTEGER,
    status TEXT NOT NULL CHECK(status IN ('running', 'completed', 'failed')),
    error_message TEXT,
    config_snapshot TEXT
);

-- Scan results
CREATE TABLE IF NOT EXISTS scan_results (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES trading_runs(id),
    symbol TEXT NOT NULL,
    scan_date DATE NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('TRADE', 'NO_TRADE')),
    pattern TEXT,
    direction TEXT,
    entry DECIMAL,
    stop DECIMAL,
    target DECIMAL,
    rr DECIMAL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Signal evaluations
CREATE TABLE IF NOT EXISTS signal_evaluations (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES trading_runs(id),
    symbol TEXT NOT NULL,
    gate_name TEXT NOT NULL,
    gate_type TEXT NOT NULL,
    passed INTEGER NOT NULL,
    value TEXT,
    threshold TEXT,
    message TEXT
);

-- Strategy versions
CREATE TABLE IF NOT EXISTS strategy_versions (
    version TEXT PRIMARY KEY,
    config_json TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT,
    is_active INTEGER NOT NULL DEFAULT 0
);

-- Experiment definitions
CREATE TABLE IF NOT EXISTS experiment_definitions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    config_json TEXT NOT NULL,
    base_strategy_version TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT,
    is_active INTEGER NOT NULL DEFAULT 0
);

-- Experiment runs
CREATE TABLE IF NOT EXISTS experiment_runs (
    id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL REFERENCES experiment_definitions(id),
    run_date DATE NOT NULL,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP,
    status TEXT NOT NULL CHECK(status IN ('running', 'completed', 'failed')),
    error_message TEXT,
    results_json TEXT
);

-- Audit events (immutable log)
CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    entity_type TEXT,
    entity_id TEXT,
    timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    user TEXT,
    details TEXT
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_positions_portfolio_id ON positions(portfolio_id);
CREATE INDEX IF NOT EXISTS idx_positions_symbol ON positions(symbol);
CREATE INDEX IF NOT EXISTS idx_transactions_portfolio_id ON transactions(portfolio_id);
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(transaction_date);
CREATE INDEX IF NOT EXISTS idx_trading_runs_date ON trading_runs(run_date);
CREATE INDEX IF NOT EXISTS idx_audit_events_timestamp ON audit_events(timestamp);
"""


class Database:
    """SQLite database wrapper with typed operations."""

    def __init__(self, path: Path | None = None):
        self.path = path or DATABASE_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None

    def _get_connection(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.path))
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def init_schema(self) -> None:
        """Create all tables if they don't exist."""
        conn = self._get_connection()
        conn.executescript(SCHEMA_SQL)
        conn.commit()

    def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None

    @staticmethod
    def _decimal_to_str(value: Decimal | float | str | None) -> str | None:
        if value is None:
            return None
        return str(Decimal(str(value)))

    @staticmethod
    def _generate_id() -> str:
        import uuid
        return str(uuid.uuid4())


# Global database instance
_db: Database | None = None


def get_db() -> Database:
    """Get or create the global database instance."""
    global _db
    if _db is None:
        _db = Database()
        _db.init_schema()
    return _db