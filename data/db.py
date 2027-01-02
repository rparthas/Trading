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

Schema changes are versioned in `MIGRATIONS` and recorded in the
`schema_migrations` table. The repository layer wraps plain SQL in typed
operations with transactional writes, decimal-safe accounting values, stable
UUID-based IDs and foreign key constraints.
"""

from __future__ import annotations

import sqlite3
import json
import hashlib
import uuid
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

DATABASE_PATH = Path(__file__).resolve().parent.parent / "data" / "db" / "trading.db"

CURRENT_SCHEMA_VERSION = 7

BASE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS portfolios (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL CHECK(type IN ('main', 'experimental')),
    initial_capital DECIMAL NOT NULL,
    currency TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    version INTEGER NOT NULL DEFAULT 1
);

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

CREATE TABLE IF NOT EXISTS executions (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(id),
    price DECIMAL NOT NULL,
    quantity INTEGER NOT NULL,
    execution_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cost DECIMAL NOT NULL DEFAULT 0,
    FOREIGN KEY (order_id) REFERENCES orders(id)
);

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

CREATE TABLE IF NOT EXISTS daily_equity (
    id TEXT PRIMARY KEY,
    portfolio_id TEXT NOT NULL REFERENCES portfolios(id),
    equity_date DATE NOT NULL,
    equity DECIMAL NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(portfolio_id, equity_date)
);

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

CREATE TABLE IF NOT EXISTS strategy_versions (
    version TEXT PRIMARY KEY,
    config_json TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT,
    is_active INTEGER NOT NULL DEFAULT 0
);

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

CREATE TABLE IF NOT EXISTS experiment_runs (
    id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL REFERENCES experiment_definitions(id),
    run_date DATE NOT NULL,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP,
    status TEXT NOT NULL CHECK(status IN ('running', 'completed', 'failed')),
    error_message TEXT,
    results_json TEXT,
    start_capital TEXT
);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    entity_type TEXT,
    entity_id TEXT,
    timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    user TEXT,
    details TEXT
);

CREATE TABLE IF NOT EXISTS order_rejections (
    order_id TEXT PRIMARY KEY,
    portfolio_id TEXT NOT NULL REFERENCES portfolios(id),
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL,
    reason TEXT NOT NULL,
    candidate_json TEXT NOT NULL,
    rejected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_positions_portfolio_id ON positions(portfolio_id);
CREATE INDEX IF NOT EXISTS idx_positions_symbol ON positions(symbol);
CREATE INDEX IF NOT EXISTS idx_transactions_portfolio_id ON transactions(portfolio_id);
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(transaction_date);
CREATE INDEX IF NOT EXISTS idx_trading_runs_date ON trading_runs(run_date);
CREATE INDEX IF NOT EXISTS idx_audit_events_timestamp ON audit_events(timestamp);
"""

BASE_SCHEMA_SQL = BASE_SCHEMA_SQL + """

CREATE TABLE IF NOT EXISTS daily_run_states (
    run_id TEXT PRIMARY KEY,
    trade_date DATE NOT NULL,
    stages TEXT NOT NULL DEFAULT '{}',
    idempotency_key TEXT,
    locked INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at DATE NOT NULL,
    updated_at DATE NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_daily_run_states_date ON daily_run_states(trade_date);
CREATE INDEX IF NOT EXISTS idx_daily_run_states_idempotency_key ON daily_run_states(idempotency_key);
"""

MIGRATIONS: dict[int, str] = {
    1: """
""" + BASE_SCHEMA_SQL + """
""",
    2: """
CREATE TABLE IF NOT EXISTS daily_run_states (
    run_id TEXT PRIMARY KEY,
    trade_date DATE NOT NULL,
    stages TEXT NOT NULL DEFAULT '{}',
    idempotency_key TEXT,
    locked INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at DATE NOT NULL,
    updated_at DATE NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_daily_run_states_date ON daily_run_states(trade_date);
CREATE INDEX IF NOT EXISTS idx_daily_run_states_idempotency_key ON daily_run_states(idempotency_key);
""",
    3: """
-- Add start_capital column to experiment_runs if it doesn't exist
-- SQLite doesn't support IF NOT EXISTS for ALTER TABLE ADD COLUMN
-- So we use a conditional approach via PRAGMA
""",
    4: """
CREATE TABLE IF NOT EXISTS detector_observations (
    id TEXT PRIMARY KEY,
    observation_id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES trading_runs(id),
    scan_id TEXT NOT NULL REFERENCES scan_results(id),
    detector_version TEXT,
    config_version TEXT,
    data_revision TEXT,
    available_at TEXT,
    source_bar_refs TEXT NOT NULL,
    record_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_detector_observations_run ON detector_observations(run_id, id);
CREATE INDEX IF NOT EXISTS idx_detector_observations_scan ON detector_observations(scan_id, id);
""",
    5: """
ALTER TABLE signal_evaluations ADD COLUMN evidence_ids TEXT NOT NULL DEFAULT '[]';
""",
    6: """
CREATE TABLE IF NOT EXISTS paper_journal_entries (
    id TEXT PRIMARY KEY,
    ordinal INTEGER NOT NULL,
    record_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_paper_journal_ordinal ON paper_journal_entries(ordinal);
INSERT OR IGNORE INTO paper_journal_entries (id, ordinal, record_json)
SELECT p.id,
       ROW_NUMBER() OVER (ORDER BY p.entry_date DESC, p.id) - 1,
       json_object(
           'id', p.id,
           'type', 'paper',
           'status', CASE WHEN p.exit_date IS NULL THEN 'open' ELSE 'closed' END,
           'symbol', p.symbol,
           'direction', p.direction,
           'entry', CAST(p.entry_price AS REAL),
           'stop', CAST(p.stop AS REAL),
           'target', CAST(p.target AS REAL),
           'shares', p.shares,
           'trade_date', p.entry_date,
           'max_holding_days', p.max_holding_days,
           'created_at', p.created_at,
           'exit_date', p.exit_date,
           'exit_price', CAST(p.exit_price AS REAL),
           'exit_reason', p.exit_reason,
           'pnl', CAST(p.realized_pnl AS REAL)
       )
FROM positions p
JOIN portfolios pf ON pf.id = p.portfolio_id
WHERE (pf.id = 'primary-paper' OR lower(pf.name) IN ('primary paper', 'primary-paper'))
  AND NOT EXISTS (SELECT 1 FROM paper_journal_entries);
""",
    7: """
CREATE TABLE IF NOT EXISTS daily_reports (
    run_id TEXT PRIMARY KEY,
    session_date DATE NOT NULL,
    generated_at TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    summary_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_daily_reports_session_date ON daily_reports(session_date);
""",
}

SCHEMA_SQL = BASE_SCHEMA_SQL


class Database:
    """SQLite database wrapper with typed operations."""

    def __init__(self, path: Path | str | None = None, *, read_only: bool = False) -> None:
        self.path = Path(path or DATABASE_PATH)
        self.read_only = read_only
        if not read_only:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None

    def _get_connection(self) -> sqlite3.Connection:
        if self._conn is None:
            if self.read_only:
                if not self.path.exists():
                    raise FileNotFoundError(f"database does not exist: {self.path}")
                uri = self.path.resolve().as_uri() + "?mode=ro"
                self._conn = sqlite3.connect(uri, uri=True, isolation_level=None)
            else:
                self._conn = sqlite3.connect(str(self.path), isolation_level=None)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON")
        return self._conn

    def init_schema(self) -> None:
        """Create all tables and apply pending migrations."""
        if self.read_only:
            raise RuntimeError("cannot initialize schema on a read-only database")
        conn = self._get_connection()
        conn.executescript(BASE_SCHEMA_SQL)

        # Ensure start_capital column exists in experiment_runs (idempotent)
        columns = conn.execute("PRAGMA table_info(experiment_runs)").fetchall()
        column_names = [col[1] for col in columns]
        if "start_capital" not in column_names:
            conn.execute("ALTER TABLE experiment_runs ADD COLUMN start_capital TEXT")

        row = conn.execute("SELECT MAX(version) AS version FROM schema_migrations").fetchone()
        current = int(row["version"]) if row is not None and row["version"] is not None else 0
        for version in range(current + 1, CURRENT_SCHEMA_VERSION + 1):
            conn.executescript(MIGRATIONS[version])
            conn.execute("INSERT INTO schema_migrations (version) VALUES (?)", (version,))
        conn.commit()

    @contextmanager
    def transaction(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        """Context manager providing a transactional write boundary."""
        conn = self._get_connection()
        conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def backup(self, destination: Path) -> Path:
        """Copy the live database to a backup file."""
        dest = Path(destination)
        dest.parent.mkdir(parents=True, exist_ok=True)
        source = self._get_connection()
        target = sqlite3.connect(str(dest), isolation_level=None)
        with target:
            source.backup(target)
        target.close()
        return dest

    def restore(self, source: Path) -> None:
        """Restore the database from a backup file."""
        target = self._get_connection()
        src = sqlite3.connect(str(source), isolation_level=None)
        with target:
            src.backup(target)
        src.close()

    def close(self) -> None:
        """Close the database connection."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def save_daily_report(self, run_id: str, session_date: str, generated_at: str,
                          strategy_version: str, summary: dict[str, Any]) -> None:
        """Persist one immutable daily report per workflow run."""
        payload = json.dumps(summary, sort_keys=True, default=str)
        with self.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO daily_reports (run_id, session_date, generated_at, strategy_version, summary_json) "
                "VALUES (?, ?, ?, ?, ?)",
                (run_id, session_date, generated_at, strategy_version, payload),
            )

    @staticmethod
    def _decimal_to_str(value: Decimal | float | str | int | None) -> str | None:
        if value is None:
            return None
        return str(Decimal(str(value)))

    @staticmethod
    def _generate_id() -> str:
        return str(uuid.uuid4())


def _to_decimal_str(value: Decimal | float | str | int | None) -> str | None:
    if value is None:
        return None
    return str(Decimal(str(value)))


def _now_ts() -> str:
    return datetime.now().isoformat(timespec="seconds")


class PortfolioRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def create(
        self,
        portfolio_id: str,
        name: str,
        type: str,
        initial_capital: Decimal | float,
        currency: str = "INR",
        version: int = 1,
    ) -> str:
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO portfolios (id, name, type, initial_capital, currency, version) VALUES (?, ?, ?, ?, ?, ?)",
                (portfolio_id, name, type, _to_decimal_str(initial_capital), currency, version),
            )
        return portfolio_id

    def get(self, portfolio_id: str) -> Any:
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM portfolios WHERE id = ?", (portfolio_id,)).fetchone()

    def list(self) -> list[Any]:
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM portfolios ORDER BY created_at DESC, id").fetchall()


class PortfolioSnapshotRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def record(
        self,
        portfolio_id: str,
        snapshot_date: date,
        cash: Decimal | float,
        long_market_value: Decimal | float = 0,
        short_market_value: Decimal | float = 0,
        realized_pnl: Decimal | float = 0,
        unrealized_pnl: Decimal | float = 0,
        transaction_costs: Decimal | float = 0,
        total_equity: Decimal | float = 0,
        gross_exposure: Decimal | float = 0,
        net_exposure: Decimal | float = 0,
    ) -> str:
        snapshot_id = f"snap:{portfolio_id}:{snapshot_date.isoformat()}"
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO portfolio_snapshots (
                    id, portfolio_id, snapshot_date, cash, long_market_value,
                    short_market_value, realized_pnl, unrealized_pnl,
                    transaction_costs, total_equity, gross_exposure, net_exposure
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(portfolio_id, snapshot_date) DO UPDATE SET
                    cash = excluded.cash,
                    long_market_value = excluded.long_market_value,
                    short_market_value = excluded.short_market_value,
                    realized_pnl = excluded.realized_pnl,
                    unrealized_pnl = excluded.unrealized_pnl,
                    transaction_costs = excluded.transaction_costs,
                    total_equity = excluded.total_equity,
                    gross_exposure = excluded.gross_exposure,
                    net_exposure = excluded.net_exposure
                """,
                (
                    snapshot_id,
                    portfolio_id,
                    snapshot_date.isoformat(),
                    _to_decimal_str(cash),
                    _to_decimal_str(long_market_value),
                    _to_decimal_str(short_market_value),
                    _to_decimal_str(realized_pnl),
                    _to_decimal_str(unrealized_pnl),
                    _to_decimal_str(transaction_costs),
                    _to_decimal_str(total_equity),
                    _to_decimal_str(gross_exposure),
                    _to_decimal_str(net_exposure),
                ),
            )
        return snapshot_id

    def get(self, portfolio_id: str, snapshot_date: date) -> Any:
        with self.db.transaction() as conn:
            return conn.execute(
                "SELECT * FROM portfolio_snapshots WHERE portfolio_id = ? AND snapshot_date = ?",
                (portfolio_id, snapshot_date.isoformat()),
            ).fetchone()

    def list(self, portfolio_id: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            if portfolio_id:
                return conn.execute(
                    "SELECT * FROM portfolio_snapshots WHERE portfolio_id = ? ORDER BY snapshot_date",
                    (portfolio_id,),
                ).fetchall()
            return conn.execute(
                "SELECT * FROM portfolio_snapshots ORDER BY portfolio_id, snapshot_date"
            ).fetchall()


class OrderRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def create(
        self,
        order_id: str,
        portfolio_id: str,
        symbol: str,
        direction: str,
        entry: Decimal | float,
        stop: Decimal | float,
        target: Decimal | float,
        shares: int,
        rr: Decimal | float,
        pattern: str,
        scan_date: date,
        strategy_version: str,
        risk_limits: dict[str, float] | None = None,
    ) -> str:
        with self.db.transaction(immediate=True) as conn:
            limits = risk_limits or self._load_risk_limits()
            reasons = self._acceptance_reasons(
                conn, portfolio_id, symbol, direction, float(entry), float(stop), int(shares), limits
            )
            if reasons:
                conn.execute(
                    "INSERT INTO order_rejections (order_id, portfolio_id, symbol, direction, reason, candidate_json) VALUES (?, ?, ?, ?, ?, ?)",
                    (order_id, portfolio_id, symbol, direction, "; ".join(reasons),
                     __import__("json").dumps({"entry": float(entry), "stop": float(stop), "shares": int(shares)})),
                )
                return order_id
            conn.execute(
                """
                INSERT INTO orders (
                    id, portfolio_id, symbol, direction, entry, stop, target,
                    shares, rr, pattern, scan_date, status, strategy_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    order_id,
                    portfolio_id,
                    symbol,
                    direction,
                    _to_decimal_str(entry),
                    _to_decimal_str(stop),
                    _to_decimal_str(target),
                    shares,
                    _to_decimal_str(rr),
                    pattern,
                    scan_date.isoformat(),
                    strategy_version,
                ),
            )
        return order_id

    @staticmethod
    def _load_risk_limits() -> dict[str, float]:
        from config import load_strategy
        risk = load_strategy().get("risk", {})
        return {
            "max_risk_per_trade_pct": float(risk.get("max_risk_per_trade_pct", 0.5)),
            "max_position_pct": float(risk.get("max_position_pct", 10.0)),
            "max_open_positions": float(risk.get("max_open_positions", 5)),
            "max_gross_exposure_pct": float(risk.get("max_gross_exposure_pct", 100.0)),
            "max_short_exposure_pct": float(risk.get("max_short_exposure_pct", 50.0)),
        }

    @staticmethod
    def _acceptance_reasons(conn, portfolio_id, symbol, direction, entry, stop, shares, limits):
        portfolio = conn.execute("SELECT initial_capital FROM portfolios WHERE id = ?", (portfolio_id,)).fetchone()
        capital = float(portfolio["initial_capital"]) if portfolio else 0.0
        if capital <= 0:
            return ["portfolio has no positive initial capital"]
        rows = conn.execute(
            "SELECT symbol, direction, entry_price AS entry, stop, shares FROM positions WHERE portfolio_id = ? AND exit_date IS NULL "
            "UNION ALL SELECT symbol, direction, entry, stop, shares FROM orders WHERE portfolio_id = ? AND status = 'pending'",
            (portfolio_id, portfolio_id),
        ).fetchall()
        reasons = []
        if shares <= 0 or entry <= 0 or stop <= 0:
            reasons.append("order quantity and prices must be positive")
        if any(r["symbol"] == symbol for r in rows):
            reasons.append("symbol already has an open position or pending order")
        risk_amount = abs(entry - stop) * shares
        if risk_amount > capital * limits["max_risk_per_trade_pct"] / 100:
            reasons.append(f"risk per trade exceeds {limits['max_risk_per_trade_pct']:.2f}%")
        notional = abs(entry) * shares
        if notional > capital * limits["max_position_pct"] / 100:
            reasons.append(f"position size exceeds {limits['max_position_pct']:.2f}%")
        if len(rows) + 1 > limits["max_open_positions"]:
            reasons.append(f"open positions exceed limit {int(limits['max_open_positions'])}")
        gross = sum(abs(float(r["entry"]) * int(r["shares"])) for r in rows) + notional
        if gross > capital * limits["max_gross_exposure_pct"] / 100:
            reasons.append(f"gross exposure exceeds {limits['max_gross_exposure_pct']:.2f}%")
        shorts = sum(abs(float(r["entry"]) * int(r["shares"])) for r in rows if r["direction"] == "SHORT")
        if direction == "SHORT":
            shorts += notional
        if shorts > capital * limits["max_short_exposure_pct"] / 100:
            reasons.append(f"short exposure exceeds {limits['max_short_exposure_pct']:.2f}%")
        return reasons

    def rejection(self, order_id: str):
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM order_rejections WHERE order_id = ?", (order_id,)).fetchone()

    def list_rejections(self, portfolio_id: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            if portfolio_id:
                return conn.execute("SELECT * FROM order_rejections WHERE portfolio_id = ? ORDER BY rejected_at, order_id",
                                    (portfolio_id,)).fetchall()
            return conn.execute("SELECT * FROM order_rejections ORDER BY rejected_at, order_id").fetchall()

    def get(self, order_id: str) -> Any:
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()

    def list(self, portfolio_id: str | None = None, status: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            query = "SELECT * FROM orders"
            clauses: list[str] = []
            params: list[Any] = []
            if portfolio_id:
                clauses.append("portfolio_id = ?")
                params.append(portfolio_id)
            if status:
                clauses.append("status = ?")
                params.append(status)
            if clauses:
                query += " WHERE " + " AND ".join(clauses)
            query += " ORDER BY order_date DESC, id"
            return conn.execute(query, params).fetchall()

    def update_status(self, order_id: str, status: str, fill_price: Decimal | float | None = None, fill_date: date | None = None) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "UPDATE orders SET status = ?, fill_price = ?, fill_date = ? WHERE id = ?",
                (status, _to_decimal_str(fill_price), fill_date.isoformat() if fill_date else None, order_id),
            )
        return cur.rowcount > 0


class ExecutionRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def record(
        self,
        execution_id: str,
        order_id: str,
        price: Decimal | float,
        quantity: int,
        execution_date: date | None = None,
        cost: Decimal | float = 0,
    ) -> str:
        ts = execution_date.isoformat() if execution_date else _now_ts()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO executions (id, order_id, price, quantity, execution_date, cost)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (execution_id, order_id, _to_decimal_str(price), quantity, ts, _to_decimal_str(cost)),
            )
        return execution_id

    def list_by_order(self, order_id: str) -> list[Any]:
        with self.db.transaction() as conn:
            return conn.execute(
                "SELECT * FROM executions WHERE order_id = ? ORDER BY execution_date, id",
                (order_id,),
            ).fetchall()


class PositionRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def open(
        self,
        position_id: str,
        portfolio_id: str,
        order_id: str,
        symbol: str,
        direction: str,
        entry_date: date,
        entry_price: Decimal | float,
        stop: Decimal | float,
        target: Decimal | float,
        shares: int,
        max_holding_days: int,
    ) -> str:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO positions (
                    id, portfolio_id, order_id, symbol, direction, entry_date,
                    entry_price, stop, target, shares, max_holding_days
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    position_id,
                    portfolio_id,
                    order_id,
                    symbol,
                    direction,
                    entry_date.isoformat(),
                    _to_decimal_str(entry_price),
                    _to_decimal_str(stop),
                    _to_decimal_str(target),
                    shares,
                    max_holding_days,
                ),
            )
        return position_id

    def close(
        self,
        position_id: str,
        exit_date: date,
        exit_price: Decimal | float,
        exit_reason: str,
        realized_pnl: Decimal | float | None = None,
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE positions
                SET exit_date = ?, exit_price = ?, closed_at = ?, exit_reason = ?, realized_pnl = ?
                WHERE id = ?
                """,
                (
                    exit_date.isoformat(),
                    _to_decimal_str(exit_price),
                    _now_ts(),
                    exit_reason,
                    _to_decimal_str(realized_pnl),
                    position_id,
                ),
            )

    def get(self, position_id: str) -> Any:
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM positions WHERE id = ?", (position_id,)).fetchone()

    def list(self, portfolio_id: str | None = None, status: str | None = None, symbol: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            query = "SELECT * FROM positions"
            clauses: list[str] = []
            params: list[Any] = []
            if portfolio_id:
                clauses.append("portfolio_id = ?")
                params.append(portfolio_id)
            if symbol:
                clauses.append("symbol = ?")
                params.append(symbol)
            if status == "open":
                clauses.append("exit_date IS NULL")
            elif status == "closed":
                clauses.append("exit_date IS NOT NULL")
            if clauses:
                query += " WHERE " + " AND ".join(clauses)
            query += " ORDER BY entry_date DESC, id"
            return conn.execute(query, params).fetchall()


class TransactionRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def record(
        self,
        transaction_id: str,
        portfolio_id: str,
        transaction_date: date,
        transaction_type: str,
        amount: Decimal | float,
        symbol: str | None = None,
        quantity: int | None = None,
        order_id: str | None = None,
        position_id: str | None = None,
    ) -> str:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO transactions (
                    id, portfolio_id, transaction_date, transaction_type,
                    symbol, amount, quantity, order_id, position_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transaction_id,
                    portfolio_id,
                    transaction_date.isoformat(),
                    transaction_type,
                    symbol,
                    _to_decimal_str(amount),
                    quantity,
                    order_id,
                    position_id,
                ),
            )
        return transaction_id

    def list(self, portfolio_id: str | None = None, symbol: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            query = "SELECT * FROM transactions"
            clauses: list[str] = []
            params: list[Any] = []
            if portfolio_id:
                clauses.append("portfolio_id = ?")
                params.append(portfolio_id)
            if symbol:
                clauses.append("symbol = ?")
                params.append(symbol)
            if clauses:
                query += " WHERE " + " AND ".join(clauses)
            query += " ORDER BY transaction_date DESC, id"
            return conn.execute(query, params).fetchall()


class DailyEquityRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def record(
        self,
        portfolio_id: str,
        equity_date: date,
        equity: Decimal | float,
    ) -> str:
        equity_id = f"eq:{portfolio_id}:{equity_date.isoformat()}"
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO daily_equity (id, portfolio_id, equity_date, equity)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(portfolio_id, equity_date) DO UPDATE SET equity = excluded.equity
                """,
                (equity_id, portfolio_id, equity_date.isoformat(), _to_decimal_str(equity)),
            )
        return equity_id

    def list(self, portfolio_id: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            if portfolio_id:
                return conn.execute(
                    "SELECT * FROM daily_equity WHERE portfolio_id = ? ORDER BY equity_date",
                    (portfolio_id,),
                ).fetchall()
            return conn.execute("SELECT * FROM daily_equity ORDER BY portfolio_id, equity_date").fetchall()


class TradingRunRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def start(
        self,
        run_date: date,
        run_type: str,
        strategy_version: str,
        config_snapshot: str | None = None,
        symbols_scanned: int = 0,
        signals_generated: int = 0,
    ) -> str:
        run_id = f"run:{uuid.uuid4()}"
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO trading_runs (
                    id, run_date, run_type, strategy_version, start_time,
                    symbols_scanned, signals_generated, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'running')
                """,
                (run_id, run_date.isoformat(), run_type, strategy_version, _now_ts(), symbols_scanned, signals_generated),
            )
        return run_id

    def complete(self, run_id: str, symbols_scanned: int, signals_generated: int) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "UPDATE trading_runs SET status = 'completed', end_time = ?, symbols_scanned = ?, signals_generated = ? WHERE id = ? AND status = 'running'",
                (_now_ts(), symbols_scanned, signals_generated, run_id),
            )
        return cur.rowcount > 0

    def fail(self, run_id: str, error_message: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "UPDATE trading_runs SET status = 'failed', end_time = ?, error_message = ? WHERE id = ? AND status = 'running'",
                (_now_ts(), error_message, run_id),
            )
        return cur.rowcount > 0

    def get(self, run_id: str) -> Any:
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM trading_runs WHERE id = ?", (run_id,)).fetchone()

    def list(self, status: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            if status:
                return conn.execute("SELECT * FROM trading_runs WHERE status = ? ORDER BY start_time DESC", (status,)).fetchall()
            return conn.execute("SELECT * FROM trading_runs ORDER BY start_time DESC").fetchall()


class ScanResultRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def record(
        self,
        run_id: str,
        symbol: str,
        scan_date: date,
        decision: str,
        pattern: str | None = None,
        direction: str | None = None,
        entry: Decimal | float | None = None,
        stop: Decimal | float | None = None,
        target: Decimal | float | None = None,
        rr: Decimal | float | None = None,
    ) -> str:
        scan_id = f"scan:{uuid.uuid4()}"
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO scan_results (
                    id, run_id, symbol, scan_date, decision, pattern, direction,
                    entry, stop, target, rr
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scan_id,
                    run_id,
                    symbol,
                    scan_date.isoformat(),
                    decision,
                    pattern,
                    direction,
                    _to_decimal_str(entry),
                    _to_decimal_str(stop),
                    _to_decimal_str(target),
                    _to_decimal_str(rr),
                ),
            )
        return scan_id

    def list(self, run_id: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            if run_id:
                return conn.execute("SELECT * FROM scan_results WHERE run_id = ? ORDER BY scan_date", (run_id,)).fetchall()
            return conn.execute("SELECT * FROM scan_results ORDER BY created_at DESC, id").fetchall()


class SignalEvaluationRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def record(
        self,
        run_id: str,
        symbol: str,
        gate_name: str,
        gate_type: str,
        passed: bool,
        value: str | None = None,
        threshold: str | None = None,
        message: str | None = None,
        evidence_ids: list[str] | tuple[str, ...] = (),
    ) -> str:
        signal_id = f"sig:{uuid.uuid4()}"
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO signal_evaluations (
                    id, run_id, symbol, gate_name, gate_type, passed, value, threshold, message, evidence_ids
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (signal_id, run_id, symbol, gate_name, gate_type, int(passed), value, threshold, message,
                 json.dumps(list(evidence_ids), separators=(",", ":"))),
            )
        return signal_id

    def list(self, run_id: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            if run_id:
                return conn.execute("SELECT * FROM signal_evaluations WHERE run_id = ? ORDER BY rowid", (run_id,)).fetchall()
            return conn.execute("SELECT * FROM signal_evaluations ORDER BY rowid").fetchall()


class StrategyVersionRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def register(self, version: str, config_json: str, created_by: str | None = None, is_active: bool = False) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO strategy_versions (version, config_json, created_by, is_active)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(version) DO UPDATE SET config_json = excluded.config_json, created_by = excluded.created_by, is_active = excluded.is_active
                """,
                (version, config_json, created_by, int(is_active)),
            )
        return cur.rowcount > 0

    def activate(self, version: str) -> bool:
        with self.db.transaction() as conn:
            conn.execute("UPDATE strategy_versions SET is_active = 0 WHERE is_active = 1")
            cur = conn.execute("UPDATE strategy_versions SET is_active = 1 WHERE version = ?", (version,))
        return cur.rowcount > 0

    def get(self, version: str) -> Any:
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM strategy_versions WHERE version = ?", (version,)).fetchone()

    def list(self) -> list[Any]:
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM strategy_versions ORDER BY created_at DESC, version").fetchall()


class ExperimentDefinitionRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def create(
        self,
        experiment_id: str,
        name: str,
        description: str,
        config_json: str,
        base_strategy_version: str,
        created_by: str | None = None,
        is_active: bool = False,
    ) -> str:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO experiment_definitions (
                    id, name, description, config_json, base_strategy_version, created_by, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (experiment_id, name, description, config_json, base_strategy_version, created_by, int(is_active)),
            )
        return experiment_id

    def list(self) -> list[Any]:
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM experiment_definitions ORDER BY created_at DESC, id").fetchall()


class ExperimentRunRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def start(self, run_id: str, experiment_id: str, run_date: date, start_capital: Decimal | None = None, results_json: str | None = None) -> str:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO experiment_runs (id, experiment_id, run_date, start_time, status, results_json, start_capital)
                VALUES (?, ?, ?, ?, 'running', ?, ?)
                """,
                (run_id, experiment_id, run_date.isoformat(), _now_ts(), results_json, str(start_capital) if start_capital else None),
            )
        return run_id

    def complete(self, run_id: str, results_json: str | None = None) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "UPDATE experiment_runs SET status = 'completed', end_time = ?, results_json = ? WHERE id = ? AND status = 'running'",
                (_now_ts(), results_json, run_id),
            )
        return cur.rowcount > 0

    def fail(self, run_id: str, error_message: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "UPDATE experiment_runs SET status = 'failed', end_time = ?, error_message = ? WHERE id = ? AND status = 'running'",
                (_now_ts(), error_message, run_id),
            )
        return cur.rowcount > 0

    def get(self, run_id: str) -> Any:
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM experiment_runs WHERE id = ?", (run_id,)).fetchone()

    def list(self, experiment_id: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            if experiment_id:
                return conn.execute("SELECT * FROM experiment_runs WHERE experiment_id = ? ORDER BY start_time", (experiment_id,)).fetchall()
            return conn.execute("SELECT * FROM experiment_runs ORDER BY start_time DESC").fetchall()


class AuditEventRepository:
    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def record(
        self,
        event_type: str,
        entity_type: str | None = None,
        entity_id: str | None = None,
        details: str | None = None,
        user: str | None = None,
    ) -> str:
        event_id = f"audit:{uuid.uuid4()}"
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO audit_events (id, event_type, entity_type, entity_id, timestamp, user, details)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, event_type, entity_type, entity_id, _now_ts(), user, details),
            )
        return event_id

    def list(self, entity_type: str | None = None, event_type: str | None = None) -> list[Any]:
        with self.db.transaction() as conn:
            query = "SELECT * FROM audit_events"
            clauses: list[str] = []
            params: list[Any] = []
            if entity_type:
                clauses.append("entity_type = ?")
                params.append(entity_type)
            if event_type:
                clauses.append("event_type = ?")
                params.append(event_type)
            if clauses:
                query += " WHERE " + " AND ".join(clauses)
            query += " ORDER BY timestamp DESC, id"
            return conn.execute(query, params).fetchall()


class DetectorObservationRepository:
    """Persistence boundary for typed ``PatternSchema`` detector records."""

    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_db()

    def save(self, record: Any, *, run_id: str, scan_id: str) -> str:
        from patterns.schema import PatternSchema

        if not isinstance(record, PatternSchema):
            raise TypeError("record must be a PatternSchema")
        if not run_id or not scan_id:
            raise ValueError("detector observations must link to both a run and scan")
        observation = record.observation
        provenance = record.provenance
        record_payload = f"{run_id}\0{scan_id}\0{record.to_json()}"
        record_id = "detector_" + hashlib.sha256(record_payload.encode("utf-8")).hexdigest()[:24]
        refs = json.dumps({"keys": observation.source_bar_keys, "range": observation.source_bar_range},
                          sort_keys=True, separators=(",", ":"))
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                """INSERT OR IGNORE INTO detector_observations
                (id, observation_id, run_id, scan_id, detector_version, config_version, data_revision,
                 available_at, source_bar_refs, record_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (record_id, observation.id, run_id, scan_id, provenance.detector_version,
                 provenance.config_version, provenance.data_revision,
                 provenance.available_at.isoformat() if provenance.available_at else None,
                 refs, record.to_json()),
            )
        return record_id

    def get(self, record_id: str) -> Any | None:
        from patterns.schema import PatternSchema

        with self.db.transaction() as conn:
            row = conn.execute("SELECT record_json FROM detector_observations WHERE id = ?", (record_id,)).fetchone()
        return PatternSchema.from_json(row["record_json"]) if row else None

    def list(self, *, run_id: str | None = None, scan_id: str | None = None) -> list[Any]:
        from patterns.schema import PatternSchema

        clauses: list[str] = []
        params: list[str] = []
        if run_id is not None:
            clauses.append("run_id = ?")
            params.append(run_id)
        if scan_id is not None:
            clauses.append("scan_id = ?")
            params.append(scan_id)
        query = "SELECT record_json FROM detector_observations"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY id"
        with self.db.transaction() as conn:
            rows = conn.execute(query, params).fetchall()
        return [PatternSchema.from_json(row["record_json"]) for row in rows]


# Global database instance
_db: Database | None = None


def get_db() -> Database:
    """Get or create the global database instance."""
    global _db
    if _db is None:
        _db = Database()
        _db.init_schema()
    return _db


def get_readonly_db() -> Database:
    """Return a database handle for read-only reporting without schema writes.

    If a process-wide database has already been opened, reuse it; queries on it
    are read-only by convention here. Otherwise open the configured file in
    SQLite read-only mode so reporting never creates a file or migrates schema.
    """
    if _db is not None:
        return _db
    return Database(DATABASE_PATH, read_only=True)
