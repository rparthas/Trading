"""Trading Analyst Agent — unified CLI entry point.

Commands:
    trading init
    trading scan [--date YYYY-MM-DD] [--verbose]
    trading analyze SYMBOL [--date YYYY-MM-DD]
    trading paper status
    trading paper positions [--direction LONG|SHORT] [--status CLOSED]
    trading paper refresh [--date YYYY-MM-DD]
    trading paper orders [--status PENDING]
    trading paper trades [--symbol SYMBOL]
    trading paper portfolio [--portfolio ID]
    trading paper positions-db [--direction LONG|SHORT] [--status OPEN]
    trading backtest --start YYYY-MM-DD --end YYYY-MM-DD [--symbols A B ...]
    trading config show
    trading health
    trading run-daily [--date YYYY-MM-DD] [--force]
    trading performance [--portfolio ID] [--historical] [--json|--csv|--format text]
    trading strategy-performance [--portfolio ID] [--version VER] [--json|--csv|--format text]
    trading scheduler install|status|uninstall|run-now
    trading experiment create|list|run|status|report|compare
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _print_json(obj: object) -> None:
    if hasattr(obj, "model_dump"):
        payload = json.loads(obj.model_dump_json())
    else:
        payload = obj
    print(json.dumps(payload, indent=2, default=str))


def _resolve_date(value: str | None) -> date:
    if value:
        return date.fromisoformat(value)
    return date.today()


def cmd_init(args: argparse.Namespace) -> int:
    dirs = [
        PROJECT_ROOT / "data" / "cache",
        PROJECT_ROOT / "data" / "cache" / "audits",
        PROJECT_ROOT / "data" / "journal",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    if args.format == "json":
        _print_json({"status": "initialized", "dirs": [str(d.relative_to(PROJECT_ROOT)) for d in dirs]})
    else:
        print("Trading Analyst Agent initialized.")
        for d in dirs:
            print(f"  + {d.relative_to(PROJECT_ROOT)}")
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    from strategy.scanner import _print_report, scan_universe

    try:
        scan_date = _resolve_date(args.date)
        result = scan_universe(scan_date)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: scan failed: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        _print_json(result)
    else:
        _print_report(result, verbose=args.verbose)
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    from strategy.scanner import analyze_stock

    try:
        scan_date = _resolve_date(args.date)
        analysis = analyze_stock(args.symbol, scan_date)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: analysis failed: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        _print_json(analysis)
    else:
        print(f"SYMBOL: {analysis.symbol} — {analysis.decision.value} ({analysis.scan_date})")
        if analysis.rejection:
            print(f"  Reason: {analysis.rejection.message}")
        if analysis.trade_plan:
            p = analysis.trade_plan
            print(f"  Pattern: {p.pattern} | Entry: {p.entry:.2f} | Stop: {p.stop:.2f} | "
                  f"Target: {p.target:.2f} | R:R {p.rr:.2f} | Shares: {p.shares}")
    return 0


def _entry_status(entry: dict) -> str:
    """Normalize a journal entry status (journal uses lowercase values)."""
    return str(entry.get("status", "")).lower()


def cmd_paper_status(args: argparse.Namespace) -> int:
    from paper.journal import load_journal

    entries = load_journal()

    if args.format == "json":
        _print_json({"total": len(entries), "entries": entries})
        return 0

    open_positions = [e for e in entries if _entry_status(e) == "open"]
    closed_positions = [e for e in entries if _entry_status(e) == "closed"]
    manual_entries = [e for e in entries if e.get("type") == "manual"]

    print(f"Paper trading status")
    print(f"  Total entries:     {len(entries)}")
    print(f"  Open positions:    {len(open_positions)}")
    print(f"  Closed positions:  {len(closed_positions)}")
    print(f"  Manual entries:    {len(manual_entries)}")
    return 0


def cmd_paper_positions(args: argparse.Namespace) -> int:
    from paper.journal import load_journal_from_db

    entries = load_journal_from_db()

    if args.direction:
        entries = [e for e in entries if e.get("direction") == args.direction]
    if args.status:
        wanted = args.status.lower()
        entries = [e for e in entries if _entry_status(e) == wanted]

    if args.format == "json":
        _print_json({"total": len(entries), "entries": entries})
        return 0

    for e in entries:
        mark = e.get("mark_price", "N/A")
        pnl = e.get("pnl") or e.get("unrealized_pnl", "N/A")
        print(
            f"{e.get('id', '-')[:8]:8s}  {e.get('symbol', '-'):12s}  "
            f"{e.get('direction', '-'):5s}  {e.get('status', '-'):8s}  "
            f"entry={e.get('entry')}  mark={mark}  pnl={pnl}"
        )
    return 0


def cmd_paper_refresh(args: argparse.Namespace) -> int:
    from paper.journal import load_journal
    from paper.positions import refresh_paper_entries

    entries = load_journal()
    as_of = _resolve_date(args.date)

    updated = refresh_paper_entries(entries, as_of=as_of)

    if args.format == "json":
        _print_json({
            "status": "refreshed",
            "paper_total": len(updated),
            "open": len([e for e in updated if _entry_status(e) == "open"]),
            "closed": len([e for e in updated if _entry_status(e) == "closed"]),
            "manual": len([e for e in updated if e.get("type") == "manual"]),
        })
    else:
        print("Paper positions refreshed.")
    return 0


def _get_db():
    """Get a read-only database handle (or injected one in tests).

    Paper read commands must not create or migrate the SQLite database. The
    write-capable ``get_db()`` path remains for commands that mutate state.
    """
    from data.db import get_readonly_db

    return get_readonly_db()


def _to_dict(row: object) -> dict:
    """Convert a sqlite3.Row (or dict) to a plain dict."""
    if isinstance(row, dict):
        return dict(row)
    return {key: row[key] for key in row.keys()}  # type: ignore[attr-defined]


def _emit_paper_read_error(
    portfolio_id: str,
    output_format: str,
    status: str,
    message: str,
) -> int:
    """Emit a clean paper read error, using structured output for JSON formats."""
    print(f"ERROR: {message}", file=sys.stderr)
    if output_format == "json":
        _print_json({
            "portfolio_id": portfolio_id,
            "valuation_status": status,
            "valuation_error": message,
        })
    return 1


def _load_positions_from_db(
    portfolio_id: str,
    direction: str | None = None,
    status: str | None = None,
    symbol: str | None = None,
) -> list[dict]:
    """Load positions for a portfolio from the database."""
    from data.db import PositionRepository

    status_key = status.lower() if status else None
    positions = PositionRepository(_get_db()).list(
        portfolio_id=portfolio_id,
        status=status_key,
        symbol=symbol,
    )
    results = [_to_dict(p) for p in positions]
    if direction:
        results = [r for r in results if r.get("direction") == direction]
    return results


def _load_orders_from_db(portfolio_id: str, status: str | None = None) -> list[dict]:
    """Load orders for a portfolio from the database."""
    from data.db import OrderRepository

    orders = OrderRepository(_get_db()).list(portfolio_id=portfolio_id, status=status)
    return [_to_dict(o) for o in orders]


def _load_transactions_from_db(portfolio_id: str, symbol: str | None = None) -> list[dict]:
    """Load transactions for a portfolio from the database."""
    from data.db import TransactionRepository

    transactions = TransactionRepository(_get_db()).list(portfolio_id=portfolio_id, symbol=symbol)
    return [_to_dict(t) for t in transactions]


def _load_portfolio_summary(portfolio_id: str) -> dict:
    """Load a portfolio summary from the database."""
    from data.db import (
        OrderRepository,
        PortfolioRepository,
        PortfolioSnapshotRepository,
        PositionRepository,
        TransactionRepository,
    )

    db = _get_db()
    portfolio = PortfolioRepository(db).get(portfolio_id)
    if portfolio is None:
        return {}

    try:
        positions = PositionRepository(db).list(portfolio_id=portfolio_id)
    except (sqlite3.Error, FileNotFoundError, RuntimeError) as exc:
        reason = f"positions query failed for portfolio {portfolio_id}: {exc}"
        portfolio_dict = _to_dict(portfolio)
        return {
            "portfolio_id": portfolio_id,
            "portfolio": portfolio_dict,
            "positions": None,
            "positions_error": reason,
            "error": reason,
            "valuation_status": "position_query_error",
            "mark_to_market": {
                "complete": False,
                "status": "incomplete",
                "valuation_status": "position_query_error",
                "valuation_error": reason,
                "current_capital": None,
                "initial_capital": float(portfolio_dict.get("initial_capital") or 0),
                "realized_pnl": None,
                "unrealized_pnl": None,
                "as_of": None,
                "marks": [],
                "missing_prices": [reason],
            },
        }
    orders = OrderRepository(db).list(portfolio_id=portfolio_id)
    transactions = TransactionRepository(db).list(portfolio_id=portfolio_id)
    snapshots = PortfolioSnapshotRepository(db).list(portfolio_id=portfolio_id)
    positions_data = [_to_dict(p) for p in positions]
    mtm = _calculate_portfolio_mark_to_market(_to_dict(portfolio), positions_data)

    summary: dict = {
        "portfolio_id": portfolio_id,
        "portfolio": _to_dict(portfolio),
        "positions": positions_data,
        "orders": [_to_dict(o) for o in orders],
        "transactions": [_to_dict(t) for t in transactions],
        "snapshots": [_to_dict(s) for s in snapshots],
        "mark_to_market": mtm,
    }
    return summary


def _calculate_portfolio_mark_to_market(portfolio: dict, positions: list[dict]) -> dict:
    """Mark open positions to the latest available cached close."""
    from data.valuation import calculate_live_mark_to_market

    return calculate_live_mark_to_market(portfolio, positions)


def cmd_paper_positions_db(args: argparse.Namespace) -> int:
    """List paper positions from the trading database."""
    from data.db import PortfolioRepository

    portfolio_id = getattr(args, "portfolio", None) or "primary-paper"
    output_format = getattr(args, "format", "text")
    try:
        db = _get_db()
        portfolio = PortfolioRepository(db).get(portfolio_id)
        if portfolio is None:
            return _emit_paper_read_error(
                portfolio_id,
                output_format,
                "missing_portfolio",
                f"portfolio {portfolio_id} not found",
            )

        positions = _load_positions_from_db(
            portfolio_id=portfolio_id,
            direction=getattr(args, "direction", None),
            status=getattr(args, "status", None),
            symbol=getattr(args, "symbol", None),
        )
    except FileNotFoundError as exc:
        return _emit_paper_read_error(
            portfolio_id, output_format, "missing_database", f"database not found: {exc}"
        )
    except sqlite3.Error as exc:
        return _emit_paper_read_error(
            portfolio_id, output_format, "database_error", f"failed to read positions: {exc}"
        )

    if output_format == "json":
        _print_json({"portfolio": portfolio_id, "positions": positions})
        return 0

    if not positions:
        print(f"No positions found for portfolio {portfolio_id}")
        return 0

    for p in positions:
        status_value = "open" if not p.get("exit_date") else "closed"
        print(
            f"{str(p.get('id') or '-')[:8]:8s}  {p.get('symbol') or '-' :12s}  "
            f"{p.get('direction') or '-':5s}  {status_value:8s}  "
            f"entry_date={p.get('entry_date')} entry_price={p.get('entry_price')} "
            f"stop={p.get('stop')} target={p.get('target')} shares={p.get('shares')}"
        )
    return 0


def cmd_paper_orders(args: argparse.Namespace) -> int:
    """List paper orders from the trading database."""
    portfolio_id = getattr(args, "portfolio", None) or "primary-paper"
    output_format = getattr(args, "format", "text")
    try:
        orders = _load_orders_from_db(
            portfolio_id=portfolio_id, status=getattr(args, "status", None)
        )
    except FileNotFoundError as exc:
        return _emit_paper_read_error(
            portfolio_id, output_format, "missing_database", f"database not found: {exc}"
        )
    except sqlite3.Error as exc:
        return _emit_paper_read_error(
            portfolio_id, output_format, "database_error", f"failed to read orders: {exc}"
        )

    if output_format == "json":
        _print_json({"portfolio": portfolio_id, "orders": orders})
        return 0

    if not orders:
        print(f"No orders found for portfolio {portfolio_id}")
        return 0

    for o in orders:
        print(
            f"{str(o.get('id') or '-')[:8]:8s}  {o.get('symbol') or '-':12s}  "
            f"{o.get('direction') or '-':6s}  {o.get('status') or '-':10s}  "
            f"entry={o.get('entry')} target={o.get('target')} shares={o.get('shares')}"
        )
    return 0


def cmd_paper_trades(args: argparse.Namespace) -> int:
    """List paper trade transactions from the trading database."""
    portfolio_id = getattr(args, "portfolio", None) or "primary-paper"
    output_format = getattr(args, "format", "text")
    try:
        transactions = _load_transactions_from_db(
            portfolio_id=portfolio_id,
            symbol=getattr(args, "symbol", None),
        )
    except FileNotFoundError as exc:
        return _emit_paper_read_error(
            portfolio_id, output_format, "missing_database", f"database not found: {exc}"
        )
    except sqlite3.Error as exc:
        return _emit_paper_read_error(
            portfolio_id, output_format, "database_error", f"failed to read trades: {exc}"
        )

    if output_format == "json":
        _print_json({"portfolio": portfolio_id, "trades": transactions})
        return 0

    if not transactions:
        print(f"No trades found for portfolio {portfolio_id}")
        return 0

    for t in transactions:
        print(
            f"{str(t.get('id') or '-')[:8]:8s}  {t.get('transaction_date')}  "
            f"{t.get('transaction_type') or '-':8s}  {t.get('symbol') or '-':12s}  "
            f"amount={t.get('amount')} qty={t.get('quantity')}"
        )
    return 0


def cmd_paper_portfolio(args: argparse.Namespace) -> int:
    """Show paper portfolio summary from the trading database."""
    portfolio_id = getattr(args, "portfolio", None) or "primary-paper"
    output_format = getattr(args, "format", "text")

    def _emit_error(status: str, message: str) -> int:
        print(f"ERROR: {message}", file=sys.stderr)
        if output_format == "json":
            _print_json({
                "portfolio_id": portfolio_id,
                "valuation_status": status,
                "valuation_error": message,
            })
        return 1

    try:
        summary = _load_portfolio_summary(portfolio_id)
    except FileNotFoundError as exc:
        return _emit_error("missing_database", f"database not found: {exc}")
    except (sqlite3.Error, RuntimeError) as exc:
        return _emit_error("database_error", f"failed to read portfolio data: {exc}")

    if not summary:
        return _emit_error(
            "missing_portfolio",
            f"portfolio {portfolio_id} not found",
        )

    if summary.get("error"):
        return _emit_error(
            summary.get("valuation_status", "position_query_error"),
            str(summary["error"]),
        )

    if output_format == "json":
        if getattr(args, "detail", False):
            order_status = {
                order.get("id"): order.get("status", "-")
                for order in summary.get("orders", [])
            }
            summary["position_details"] = [
                {
                    **mark,
                    "order_status": order_status.get(mark.get("order_id"), "-"),
                }
                for mark in summary.get("mark_to_market", {}).get("marks", [])
            ]
        _print_json(summary)
        return 0

    portfolio = summary.get("portfolio") or {}
    mtm = summary.get("mark_to_market") or {}
    currency = portfolio.get("currency", "")
    currency_prefix = "₹" if currency == "INR" else f"{currency} "
    print(f"Paper portfolio — {portfolio_id}")
    print(f"  Name:            {portfolio.get('name', '-')}")
    print(f"  Type:            {portfolio.get('type', '-')}")
    print(f"  Initial capital: {portfolio.get('initial_capital', '-')}")
    current_capital = mtm.get("current_capital")
    current_display = f"{currency_prefix}{current_capital:,.2f}" if current_capital is not None else "Unavailable"
    unrealized_raw = mtm.get("unrealized_pnl")
    if unrealized_raw is None:
        unrealized_display = "Unavailable"
    else:
        unrealized = float(unrealized_raw)
        unrealized_display = (
            f"-{currency_prefix}{abs(unrealized):,.2f}"
            if unrealized < 0
            else f"{currency_prefix}{unrealized:,.2f}"
        )
    print(f"  Current capital: {current_display}")
    print(f"  Unrealized P&L:  {unrealized_display}")
    if mtm.get("as_of"):
        print(f"  Marks as of:     {mtm['as_of']}")
    if not mtm.get("complete", False):
        reason = mtm.get("valuation_error") or "; ".join(mtm.get("missing_prices") or [])
        print(f"  Valuation:       incomplete{(' — ' + reason) if reason else ''}")
        if mtm.get("missing_prices"):
            print(f"  Missing marks:   {'; '.join(str(p) for p in mtm['missing_prices'])}")
    elif mtm.get("missing_prices"):
        print(f"  Missing marks:   {'; '.join(str(p) for p in mtm['missing_prices'])}")
    print(f"  Currency:        {portfolio.get('currency', '-')}")
    print(f"  Positions:       {len(summary.get('positions') or [])}")
    print(f"  Orders:          {len(summary.get('orders') or [])}")
    print(f"  Trades:          {len(summary.get('transactions') or [])}")
    marks = mtm.get("marks") or []
    if getattr(args, "detail", False) and marks:
        order_status = {
            order.get("id"): order.get("status", "-")
            for order in summary.get("orders", [])
        }
        print("\nOpen positions — mark-to-market")
        print("  Symbol       Side   Qty  Order    Entry       Latest      P&L")
        for mark in marks:
            pnl = float(mark["unrealized_pnl"])
            pnl_display = (
                f"-{currency_prefix}{abs(pnl):,.2f}"
                if pnl < 0 else f"{currency_prefix}{pnl:,.2f}"
            )
            print(
                f"  {mark['symbol']:12s} {mark['direction']:5s} "
                f"{mark['shares']:4d} {order_status.get(mark.get('order_id'), '-'):8s} "
                f"{currency_prefix}{mark['entry_price']:>9,.2f} "
                f"{currency_prefix}{mark['mark_price']:>9,.2f} {pnl_display:>14s}"
            )
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    from backtest.engine import run_backtest
    from config.loader import load_strategy_config
    from data.loader import load_ohlcv
    from data.universe import load_universe

    try:
        start = date.fromisoformat(args.start)
        end = date.fromisoformat(args.end)
    except ValueError as exc:
        print(f"ERROR: invalid date: {exc}", file=sys.stderr)
        return 2

    if end < start:
        print(f"ERROR: end date {end} is before start date {start}", file=sys.stderr)
        return 2

    symbols = args.symbols or load_universe().to_nse_symbols()
    # Pass the full strategy config (includes patterns, gates, risk sections)
    # so the engine receives the complete effective configuration.
    from config.loader import load_strategy as load_strategy_yaml
    cfg = load_strategy_yaml()

    try:
        result = run_backtest(symbols, start, end, cfg, loader=load_ohlcv)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: backtest failed: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        # Convert BacktestResult to a structured dict for JSON output
        if hasattr(result, "to_dict"):
            result = result.to_dict()
        _print_json(result)
    else:
        from backtest.reports import print_summary
        print_summary(result)
    return 0


def _print_config_yaml(data: object) -> None:
    """Serialize configuration as readable, lossless YAML."""
    from collections.abc import Mapping
    from enum import Enum

    import yaml

    class _ConfigDumper(yaml.SafeDumper):
        def increase_indent(self, flow: bool = False, indentless: bool = False):
            return super().increase_indent(flow, False)

    def plain(value: object) -> object:
        if isinstance(value, Mapping):
            return {str(k): plain(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [plain(v) for v in value]
        if isinstance(value, (set, frozenset)):
            return [plain(v) for v in sorted(value, key=str)]
        if hasattr(value, "model_dump"):
            return plain(value.model_dump())
        if isinstance(value, Enum):
            return plain(value.value)
        if value is None or isinstance(value, (str, int, float, bool, bytes)):
            return value
        return str(value)

    print(
        yaml.dump(
            plain(data),
            Dumper=_ConfigDumper,
            sort_keys=False,
            default_flow_style=False,
            allow_unicode=True,
            width=120,
        ).rstrip("\n")
    )


def cmd_config_show(args: argparse.Namespace) -> int:
    from config.loader import load_strategy_config
    from config.loader import load_strategy as load_strategy_yaml

    cfg = load_strategy_config()
    # Merge the full YAML strategy config (includes gates, risk, patterns)
    full_cfg = load_strategy_yaml()
    merged = full_cfg.copy()
    merged["version"] = cfg.version

    if args.format == "json":
        _print_json(merged)
    else:
        _print_config_yaml(merged)
    return 0


def cmd_health(args: argparse.Namespace) -> int:
    from data.db import get_db

    checks = {"config": False, "db": False, "cache": False, "universe": False}

    try:
        from config.loader import load_strategy_config
        load_strategy_config()
        checks["config"] = True
    except Exception as exc:  # noqa: BLE001
        checks["config_error"] = str(exc)

    try:
        db = get_db()
        checks["db"] = True
        checks["db_path"] = str(db.path)
    except Exception as exc:  # noqa: BLE001
        checks["db_error"] = str(exc)

    try:
        from config.settings import get_settings
        from data.cache import OHLCVCache

        OHLCVCache(get_settings().market_data.cache_dir)
        checks["cache"] = True
    except Exception as exc:  # noqa: BLE001
        checks["cache_error"] = str(exc)

    try:
        from data.universe import load_universe

        load_universe()
        checks["universe"] = True
    except Exception as exc:  # noqa: BLE001
        checks["universe_error"] = str(exc)

    if args.format == "json":
        _print_json(checks)
    else:
        print("System health check")
        for k, v in checks.items():
            if k.endswith("_error"):
                print(f"  {k.replace('_error', '')}: ERROR - {v}")
            else:
                status = "OK" if v else "FAIL"
                print(f"  {k}: {status}")
    return 0 if checks.get("config") else 1


# Performance reporting commands

def _print_json_dict(data: dict) -> None:
    print(json.dumps(data, indent=2, default=str))


def cmd_portfolio_performance(args: argparse.Namespace) -> int:
    """Generate a portfolio performance report.

    Metrics include initial capital, cash, long/short market value,
    total equity, realized/unrealized P&L, returns (daily, cumulative,
    CAGR, max drawdown), exposures, and transaction/borrowing costs.
    Reporting reads SQLite in read-only mode and distinguishes a missing
    database from a missing portfolio. Error valuations (for example failed
    position queries) emit only a clean error/status response and exit 1.
    """
    from data.performance import PortfolioPerformanceCalculator

    portfolio = getattr(args, "portfolio", None) or "primary-paper"
    include_historical = bool(getattr(args, "historical", False))

    # Determine output format. --json / --csv take precedence over --format.
    output_format = getattr(args, "format", "text")
    if getattr(args, "json", False):
        output_format = "json"
    elif getattr(args, "csv", False):
        output_format = "csv"

    def _emit_lookup_error(status: str, message: str) -> int:
        print(f"ERROR: {message}", file=sys.stderr)
        if output_format == "json":
            _print_json_dict({
                "portfolio_id": portfolio,
                "valuation_status": status,
                "valuation_error": message,
            })
        elif output_format == "csv":
            print("metric,value")
            print(f"portfolio_id,{portfolio}")
            print(f"valuation_status,{status}")
            print(f"valuation_error,{message.replace(',', ';').replace(chr(10), ' ')}")
        return 1

    try:
        calc = PortfolioPerformanceCalculator(portfolio)
        lookup_status = calc.portfolio_status()
    except Exception as exc:  # noqa: BLE001
        return _emit_lookup_error("database_error", f"failed to build performance report: {exc}")

    if lookup_status == "missing_database":
        path = getattr(calc.db, "path", "<unknown>")
        return _emit_lookup_error("missing_database", f"database not found: {path}")
    if lookup_status == "database_error":
        return _emit_lookup_error("database_error", "failed to query portfolios table")
    if lookup_status == "missing_portfolio":
        return _emit_lookup_error("missing_portfolio", f"portfolio {portfolio} not found")

    error_statuses = {"position_query_error", "database_error"}

    try:
        core = calc.current_metrics()
    except Exception as exc:  # noqa: BLE001
        return _emit_lookup_error("database_error", f"failed to build performance report: {exc}")

    # Error valuations emit only a clean error/status response, never partial metrics.
    if core.get("valuation_status") in error_statuses:
        status = str(core.get("valuation_status"))
        return _emit_lookup_error(
            status, str(core.get("valuation_error") or status)
        )

    try:
        if output_format == "json":
            report = calc.to_json(include_historical=include_historical)
            _print_json_dict(report)
            return 0
        if output_format == "csv":
            report_csv = calc.to_csv(include_historical=include_historical)
            print(report_csv)
            return 0
    except Exception as exc:  # noqa: BLE001
        return _emit_lookup_error("database_error", f"failed to build performance report: {exc}")

    # Text report
    def _fmt(value: object) -> str:
        if value is None:
            return "Unavailable"
        return f"{value:.2f}" if hasattr(value, "__format__") else str(value)

    valuation_complete = bool(core.get("valuation_complete", True))
    print(f"Portfolio performance report — {portfolio}")
    print(f"  Snapshot date:       {core['snapshot_date']}")
    print(f"  Initial capital:     {_fmt(core['initial_capital'])}")
    print(f"  Cash:                {_fmt(core['cash'])}  (stored snapshot)")
    print(f"  Long market value:   {_fmt(core['long_mv'])}  (stored snapshot)")
    print(f"  Short liability:     {_fmt(core['short_liability'])}  (stored snapshot)")
    print(f"  Total equity:        {_fmt(core['total_equity'])}  (live mark-to-market)")
    print(f"  Realized P&L:        {_fmt(core['realized_pnl'])}  (live)")
    print(f"  Unrealized P&L:      {_fmt(core['unrealized_pnl'])}  (live)")
    print(f"  Transaction costs:   {_fmt(core['transaction_costs'])}  (stored snapshot)")
    print(f"  Borrowing costs:     {_fmt(core['borrowing_costs'])}  (stored snapshot)")
    print(f"  Gross exposure:      {_fmt(core['gross_exposure'])}  (stored snapshot)")
    print(f"  Net exposure:        {_fmt(core['net_exposure'])}  (stored snapshot)")
    if core.get("ledger_snapshot_date"):
        print(f"  Ledger snapshot:     {core['ledger_snapshot_date']} (stored ledger equity {_fmt(core.get('ledger_total_equity'))})")
    if core.get("valuation_as_of"):
        print(f"  Marks as of:         {core['valuation_as_of']}")
    if not valuation_complete:
        detail = core.get("valuation_error") or "; ".join(core.get("missing_prices") or [])
        status_label = core.get("valuation_status") or "incomplete"
        print(f"  Valuation:           {status_label}{(' — ' + detail) if detail else ''}")
    if include_historical:
        curve = calc._get_historical_equity_curve()
        if not curve:
            print("  Historical metrics:  unavailable — no daily_equity history recorded")
        else:
            print(f"  Cumulative returns:  {calc.cumulative_returns():.4f}%")
            print(f"  CAGR:                {calc.cagr():.4f}%")
            dd = calc.max_drawdown()
            print(f"  Max drawdown:        {dd['max_drawdown']:.4f}")
    return 0


def cmd_strategy_performance(args: argparse.Namespace) -> int:
    """Generate a strategy-level performance attribution report.

    Metrics include qualified signals, executed trades, rejected orders,
    win rate, average win/loss, expectancy, profit factor, max drawdown,
    avg holding period, avg R-multiple, consecutive wins/losses.
    Segmented by pattern, direction, market regime, qualification gate,
    holding period, and exit/rejection reason.
    """
    from data.strategy_performance import StrategyPerformanceAnalyzer

    portfolio = getattr(args, "portfolio", None) or "primary-paper"
    version = getattr(args, "version", None)

    # Determine output format
    output_format = getattr(args, "format", "text")
    if getattr(args, "json", False):
        output_format = "json"
    elif getattr(args, "csv", False):
        output_format = "csv"

    try:
        analyzer = StrategyPerformanceAnalyzer(portfolio_id=portfolio, strategy_version=version)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: failed to build strategy performance report: {exc}", file=sys.stderr)
        return 1

    if output_format == "json":
        _print_json_dict(analyzer.to_json(portfolio_id=portfolio, strategy_version=version))
        return 0
    if output_format == "csv":
        print(analyzer.to_csv(portfolio_id=portfolio, strategy_version=version))
        return 0

    # Text report
    result = analyzer.analyze(portfolio_id=portfolio, strategy_version=version)
    print(f"Strategy performance report — portfolio={portfolio}, version={version or 'latest'}")
    print(f"  Sample size: {result.get('sample_size', 0)}")
    print(f"  Low sample:  {result.get('low_sample', True)}")

    overall = result.get("overall", {})
    if "error" not in overall:
        print(f"  Total trades:         {overall.get('total_trades', 0)}")
        print(f"  Win rate:             {overall.get('win_rate', 0):.2%}")
        print(f"  Avg win:              {overall.get('avg_win', 0):.2f}")
        print(f"  Avg loss:             {overall.get('avg_loss', 0):.2f}")
        print(f"  Expectancy:           {overall.get('expectancy', 0):.2f}")
        print(f"  Profit factor:        {overall.get('profit_factor', 0):.2f}")
        print(f"  Max drawdown:         {overall.get('max_drawdown', 0):.2f}")
        print(f"  Avg holding period:   {overall.get('avg_holding_period_days', 0):.1f} days")
        print(f"  Avg R-multiple:       {overall.get('avg_r_multiple', 0):.2f}")
        print(f"  Max consecutive wins: {overall.get('max_consecutive_wins', 0)}")
        print(f"  Max consecutive losses: {overall.get('max_consecutive_losses', 0)}")
    else:
        print(f"  Error: {overall.get('error')}")

    # Direction breakdown
    by_dir = result.get("by_direction", {})
    if by_dir:
        print("\nBy direction:")
        for direction, metrics in by_dir.items():
            if "error" not in metrics:
                print(f"  {direction}: trades={metrics.get('total_trades',0)}, wr={metrics.get('win_rate',0):.2%}, exp={metrics.get('expectancy',0):.2f}")

    # Pattern breakdown
    by_pattern = result.get("by_pattern", {})
    if by_pattern:
        print("\nBy pattern:")
        for pattern, metrics in by_pattern.items():
            if "error" not in metrics:
                print(f"  {pattern}: trades={metrics.get('total_trades',0)}, wr={metrics.get('win_rate',0):.2%}")

    # Rejection breakdown
    rejected = result.get("rejected_orders", {})
    if rejected:
        print(f"\nRejected orders: {rejected.get('total', 0)}")
        for reason, count in rejected.get("by_reason", {}).items():
            print(f"  {reason}: {count}")

    return 0


def cmd_run_daily(args: argparse.Namespace) -> int:
    """Execute the daily trading workflow (run-daily)."""
    from strategy.run_daily import cmd_run_daily
    return cmd_run_daily(args)


def cmd_scheduler(args: argparse.Namespace) -> int:
    """Manage macOS launchd scheduler."""
    from scripts.scheduler_launchd import main as scheduler_main
    return scheduler_main(args)


# Experiment commands

def cmd_experiment_create(args: argparse.Namespace) -> int:
    """Create a new experimental portfolio for strategy testing."""
    from data.db import get_db, ExperimentDefinitionRepository, PortfolioRepository
    from data.portfolio import PortfolioAccount
    from decimal import Decimal
    import uuid

    name = args.name
    description = args.description or ""
    initial_capital = Decimal(str(args.capital))
    strategy_version = args.version or "latest"
    portfolio_id = args.portfolio or f"exp-{uuid.uuid4().hex[:8]}"

    # Create portfolio if it doesn't exist
    portfolio_repo = PortfolioRepository()
    existing = portfolio_repo.get(portfolio_id)
    if existing is None:
        portfolio_repo.create(
            portfolio_id=portfolio_id,
            name=name,
            type="experimental",
            initial_capital=initial_capital,
            currency="INR",
        )

    # Create experiment definition
    exp_repo = ExperimentDefinitionRepository()
    config_json = json.dumps({
        "initial_capital": str(initial_capital),
        "strategy_version": strategy_version,
        "description": description,
    })
    exp_id = exp_repo.create(
        experiment_id=str(uuid.uuid4()),
        name=name,
        description=description,
        config_json=config_json,
        base_strategy_version=strategy_version,
    )

    if args.format == "json":
        _print_json({"experiment_id": exp_id, "portfolio_id": portfolio_id, "status": "created"})
    else:
        print(f"Experiment created:")
        print(f"  Experiment ID: {exp_id}")
        print(f"  Portfolio ID:  {portfolio_id}")
        print(f"  Name:          {name}")
        print(f"  Initial Capital: {initial_capital:.2f}")
    return 0


def cmd_experiment_list(args: argparse.Namespace) -> int:
    """List all experimental portfolios."""
    from data.db import get_db, ExperimentDefinitionRepository

    exp_repo = ExperimentDefinitionRepository()
    experiments = exp_repo.list()

    # Convert rows to dicts
    experiments = [dict(e) for e in experiments]

    if args.format == "json":
        _print_json(experiments)
        return 0

    if not experiments:
        print("No experiments found.")
        return 0

    print(f"{'ID':<36} {'Name':<20} {'Description':<30} {'Strategy Version':<15} {'Active'}")
    print("-" * 110)
    for exp in experiments:
        is_active = "Yes" if exp.get("is_active") else "No"
        desc = (exp.get("description") or "")[:28]
        print(f"{exp['id']:<36} {exp['name']:<20} {desc:<30} {exp.get('base_strategy_version', ''):<15} {is_active}")
    return 0


def cmd_experiment_run(args: argparse.Namespace) -> int:
    """Run an experiment (backtest or live simulation) with parameter overrides."""
    from data.db import get_db, ExperimentDefinitionRepository, ExperimentRunRepository
    from datetime import date
    from decimal import Decimal
    import uuid

    exp_id = args.experiment_id
    run_date = _resolve_date(args.date)
    start_capital = Decimal(str(args.capital)) if args.capital else Decimal("500000.00")

    exp_repo = ExperimentDefinitionRepository()
    experiments = [dict(e) for e in exp_repo.list()]
    exp = None
    for e in experiments:
        if e["id"] == exp_id:
            exp = e
            break

    if not exp:
        print(f"ERROR: Experiment {exp_id} not found", file=sys.stderr)
        return 1

    # Parse config and overrides
    import json
    config = json.loads(exp.get("config_json") or "{}")
    strategy_version = config.get("strategy_version") or exp.get("base_strategy_version") or "latest"
    overrides = json.loads(args.overrides) if args.overrides else {}

    # Create experiment run
    run_repo = ExperimentRunRepository()
    run_id = run_repo.start(
        run_id=str(uuid.uuid4()),
        experiment_id=exp_id,
        run_date=run_date,
        start_capital=start_capital,
    )

    if args.format == "json":
        _print_json({"run_id": run_id, "experiment_id": exp_id, "status": "started"})
    else:
        print(f"Experiment run started:")
        print(f"  Run ID:        {run_id}")
        print(f"  Experiment ID: {exp_id}")
        print(f"  Run Date:      {run_date}")
        print(f"  Start Capital: {start_capital:.2f}")
        print(f"  Strategy Ver:  {strategy_version}")
        if overrides:
            print(f"  Overrides:     {json.dumps(overrides)}")
    return 0


def cmd_experiment_status(args: argparse.Namespace) -> int:
    """Check experiment run status."""
    from data.db import get_db, ExperimentDefinitionRepository, ExperimentRunRepository

    exp_id = args.experiment_id
    run_id = args.run_id

    run_repo = ExperimentRunRepository()

    if run_id:
        run = run_repo.get(run_id)
        runs = [run] if run else []
    else:
        runs = run_repo.list(experiment_id=exp_id)

    if args.format == "json":
        _print_json([dict(r) for r in runs if r])
        return 0

    if not runs or not runs[0]:
        print("No runs found.")
        return 0

    for run in runs:
        print(f"Run ID:        {run['id']}")
        print(f"Experiment ID: {run['experiment_id']}")
        print(f"Run Date:      {run['run_date']}")
        print(f"Status:        {run['status']}")
        print(f"Start Capital: {run['start_capital']}")
        print(f"Start Time:    {run['start_time']}")
        print(f"End Time:      {run['end_time'] or 'N/A'}")
        print(f"Error:         {run['error_message'] or 'N/A'}")
        print("-" * 40)
    return 0


def cmd_experiment_report(args: argparse.Namespace) -> int:
    """Generate experiment performance report."""
    from data.db import get_db, ExperimentDefinitionRepository, ExperimentRunRepository
    from data.performance import PortfolioPerformanceCalculator

    exp_id = args.experiment_id
    run_id = args.run_id

    exp_repo = ExperimentDefinitionRepository()
    run_repo = ExperimentRunRepository()

    # Get experiment
    experiments = [dict(e) for e in exp_repo.list()]
    exp = None
    for e in experiments:
        if e["id"] == exp_id:
            exp = e
            break

    if not exp:
        print(f"ERROR: Experiment {exp_id} not found", file=sys.stderr)
        return 1

    # Get runs
    if run_id:
        runs = [run_repo.get(run_id)]
    else:
        runs = run_repo.list(experiment_id=exp_id)
    runs = [dict(r) for r in runs if r]

    if not runs:
        print("No runs found for this experiment.")
        return 0

    # Generate report
    import json
    config = json.loads(exp.get("config_json", "{}"))
    portfolio_id = config.get("portfolio_id", f"exp-{exp_id[:8]}")

    if args.format == "json":
        _print_json({
            "experiment_id": exp_id,
            "experiment_name": exp["name"],
            "runs": runs,
        })
        return 0

    print(f"Experiment Report — {exp['name']} ({exp_id})")
    print(f"  Strategy Version: {exp.get('base_strategy_version', 'latest')}")
    print(f"  Total Runs:       {len(runs)}")

    for run in runs:
        print(f"\n  Run: {run['id'][:8]}...")
        print(f"    Date:       {run['run_date']}")
        print(f"    Status:     {run['status']}")
        start_cap = run.get('start_capital')
        if start_cap:
            print(f"    Start Cap:  {float(start_cap):.2f}")
        if run.get("results_json"):
            try:
                results = json.loads(run["results_json"])
                print(f"    End Cap:    {results.get('end_capital', 'N/A')}")
                print(f"    Total P&L:  {results.get('total_pnl', 'N/A')}")
                print(f"    P&L %:      {results.get('total_pnl_pct', 'N/A'):.2f}%")
            except:
                pass
    return 0


def cmd_experiment_compare(args: argparse.Namespace) -> int:
    """Compare two experiments."""
    from data.db import get_db, ExperimentDefinitionRepository, ExperimentRunRepository

    exp_a = args.experiment_a
    exp_b = args.experiment_b

    exp_repo = ExperimentDefinitionRepository()

    # Get both experiments
    experiments = [dict(e) for e in exp_repo.list()]
    exp_a_data = None
    exp_b_data = None
    for e in experiments:
        if e["id"] == exp_a:
            exp_a_data = e
        elif e["id"] == exp_b:
            exp_b_data = e

    if not exp_a_data:
        print(f"ERROR: Experiment {exp_a} not found", file=sys.stderr)
        return 1
    if not exp_b_data:
        print(f"ERROR: Experiment {exp_b} not found", file=sys.stderr)
        return 1

    run_repo = ExperimentRunRepository()
    runs_a = [dict(r) for r in run_repo.list(experiment_id=exp_a)]
    runs_b = [dict(r) for r in run_repo.list(experiment_id=exp_b)]

    if args.format == "json":
        _print_json({
            "experiment_a": {"id": exp_a, "name": exp_a_data["name"], "runs": runs_a},
            "experiment_b": {"id": exp_b, "name": exp_b_data["name"], "runs": runs_b},
        })
        return 0

    print(f"Experiment Comparison")
    print(f"{'Metric':<25} {exp_a_data['name'][:20]:<22} {exp_b_data['name'][:20]:<22}")
    print("-" * 70)
    print(f"{'Experiment ID':<25} {exp_a[:20]:<22} {exp_b[:20]:<22}")
    print(f"{'Strategy Version':<25} {exp_a_data.get('base_strategy_version', ''):<22} {exp_b_data.get('base_strategy_version', ''):<22}")
    print(f"{'Total Runs':<25} {len(runs_a):<22} {len(runs_b):<22}")

    # Calculate aggregate metrics for completed runs
    for label, runs, exp_data in [("A", runs_a, exp_a_data), ("B", runs_b, exp_b_data)]:
        completed = [r for r in runs if r and r["status"] == "completed"]
        if completed:
            import json
            total_pnl = sum(json.loads(r.get("results_json", "{}")).get("total_pnl", 0) for r in completed)
            print(f"{'Completed Runs P&L':<25} {total_pnl:<22.2f}")

    return 0




def cmd_diagnostics_daily(args: argparse.Namespace) -> int:
    """Run daily scan diagnostics and persist evaluation evidence."""
    from strategy.diagnostics import scan_funnel, format_funnel_report

    scan_date = _resolve_date(args.date)
    funnel = scan_funnel(scan_date)

    report = format_funnel_report(funnel)
    print(report)

    if args.format == "json":
        _print_json(funnel)
    return 0


def cmd_diagnostics_symbol(args: argparse.Namespace) -> int:
    """Get diagnostics for a single symbol."""
    from strategy.diagnostics import scan_funnel

    scan_date = _resolve_date(args.date)
    funnel = scan_funnel(scan_date, symbols=[args.symbol])

    if args.format == "json":
        _print_json(funnel)
    else:
        print(f"Diagnostics for {args.symbol} — {scan_date}")
        print(f"  Stages: {funnel.get('stages', {})}")
        misses = funnel.get("near_misses", [])
        for m in misses:
            print(f"  {m.get('symbol', '')}: {m.get('reason', '')}")
    return 0


def cmd_diagnostics_rejections(args: argparse.Namespace) -> int:
    """List rejected signals/orders."""
    from data.db import get_db, OrderRepository, ExecutionRepository

    order_repo = OrderRepository()
    orders = order_repo.list(status="rejected")
    rejected = [dict(order) for order in orders]
    rejected.extend({"id": row["order_id"], "symbol": row["symbol"],
                     "direction": row["direction"], "status": "rejected",
                     "reason": row["reason"]}
                    for row in order_repo.list_rejections())

    if args.format == "json":
        _print_json(rejected)
        return 0

    if not rejected:
        print("No rejected orders found.")
        return 0

    for o in rejected:
        print(f"Order: {o['id']} | Symbol: {o.get('symbol', '')} | Direction: {o.get('direction', '')} | Status: {o.get('status', '')} | Reason: {o.get('reason', '')}")
    return 0


def cmd_diagnostics_signals(args: argparse.Namespace) -> int:
    """List signals for a given direction."""
    from data.db import get_db, OrderRepository

    order_repo = OrderRepository()
    orders = order_repo.list()

    signals = [o for o in orders if o.get("status") == "pending" and o.get("direction") == args.direction]

    if args.format == "json":
        _print_json([dict(s) for s in signals])
        return 0

    if not signals:
        print(f"No {args.direction} signals found.")
        return 0

    for s in signals:
        print(f"Signal: {s.get('id', '')} | Symbol: {s.get('symbol', '')} | Direction: {s.get('direction', '')}")
    return 0




def cmd_regime(args: argparse.Namespace) -> int:
    """Classify market regime for research."""
    from data.regime import classify_regime, MarketRegime
    from config.models import RegimeConfig
    import pandas as pd

    # Get historical data for regime classification
    from data.loader import load_ohlcv
    from data.universe import load_universe
    from datetime import date

    symbols = args.symbols if args.symbols else load_universe().to_nse_symbols()
    scan_date = _resolve_date(args.date)
    history_start = scan_date - timedelta(days=365)

    regime_results = []
    for symbol in symbols:
        try:
            df = load_ohlcv(symbol, history_start, scan_date)
            if df is None or df.empty:
                continue
            regime = classify_regime(df, RegimeConfig())
            regime_results.append({
                "symbol": symbol,
                "date": regime.date.isoformat(),
                "regime": regime.regime,
                "confidence": regime.confidence,
                "indicators": regime.indicators,
                "explanation": regime.explanation,
            })
        except Exception as e:
            regime_results.append({
                "symbol": symbol,
                "date": scan_date.isoformat(),
                "regime": "insufficient_data",
                "confidence": 0.0,
                "indicators": {},
                "explanation": str(e),
            })

    if args.format == "json":
        _print_json({"date": scan_date.isoformat(), "regimes": regime_results})
        return 0

    from collections import Counter
    counts = Counter(r["regime"] for r in regime_results)
    print(f"Market Regime Classification — {scan_date}")
    print(f"  Symbols classified: {len(regime_results)}")
    for regime, count in sorted(counts.items()):
        print(f"  {regime}: {count}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="trading", description="Trading Analyst Agent CLI")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    sub = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = sub.add_parser("init", help="Initialize local data directories")
    p_init.add_argument("--format", choices=["text", "json"], default="text")
    p_init.set_defaults(func=cmd_init)

    # scan
    p_scan = sub.add_parser("scan", help="Scan the universe for trade setups")
    p_scan.add_argument("--date", help="Scan date (YYYY-MM-DD)")
    p_scan.add_argument("--verbose", "-v", action="store_true", help="Show funnel report")
    p_scan.add_argument("--format", choices=["text", "json"], default="text")
    p_scan.set_defaults(func=cmd_scan)

    # analyze
    p_analyze = sub.add_parser("analyze", help="Analyze a single symbol")
    p_analyze.add_argument("symbol", help="NSE symbol, e.g. RELIANCE")
    p_analyze.add_argument("--date", help="Scan date (YYYY-MM-DD)")
    p_analyze.add_argument("--format", choices=["text", "json"], default="text")
    p_analyze.set_defaults(func=cmd_analyze)

    # paper trading
    p_paper = sub.add_parser("paper", help="Paper-trading commands")
    paper_sub = p_paper.add_subparsers(dest="paper_command", required=True)

    p_status = paper_sub.add_parser("status", help="Paper-trading status")
    p_status.add_argument("--format", choices=["text", "json"], default="text")
    p_status.set_defaults(func=cmd_paper_status)

    p_positions = paper_sub.add_parser("positions", help="List paper positions")
    p_positions.add_argument("--direction", choices=["LONG", "SHORT"])
    p_positions.add_argument("--status", choices=["OPEN", "CLOSED"], default=None)
    p_positions.add_argument("--format", choices=["text", "json"], default="text")
    p_positions.set_defaults(func=cmd_paper_positions)

    p_refresh = paper_sub.add_parser("refresh", help="Refresh open paper positions")
    p_refresh.add_argument("--date", help="Refresh as of date (YYYY-MM-DD)")
    p_refresh.add_argument("--format", choices=["text", "json"], default="text")
    p_refresh.set_defaults(func=cmd_paper_refresh)

    p_orders = paper_sub.add_parser("orders", help="List paper orders")
    p_orders.add_argument("--portfolio", default="primary-paper", help="Portfolio ID")
    p_orders.add_argument("--status", choices=["pending", "filled", "rejected", "cancelled", "open", "closed"])
    p_orders.add_argument("--format", choices=["text", "json"], default="text")
    p_orders.set_defaults(func=cmd_paper_orders)

    p_trades = paper_sub.add_parser("trades", help="List paper trade transactions")
    p_trades.add_argument("--portfolio", default="primary-paper", help="Portfolio ID")
    p_trades.add_argument("--symbol")
    p_trades.add_argument("--format", choices=["text", "json"], default="text")
    p_trades.set_defaults(func=cmd_paper_trades)

    p_portfolio = paper_sub.add_parser("portfolio", help="Show paper portfolio summary")
    p_portfolio.add_argument("--portfolio", default="primary-paper", help="Portfolio ID")
    p_portfolio.add_argument("--detail", action="store_true", help="Show per-position mark-to-market P&L")
    p_portfolio.add_argument("--format", choices=["text", "json"], default="text")
    p_portfolio.set_defaults(func=cmd_paper_portfolio)

    p_positions_db = paper_sub.add_parser("positions-db", help="List paper positions from database")
    p_positions_db.add_argument("--portfolio", default="primary-paper", help="Portfolio ID")
    p_positions_db.add_argument("--direction", choices=["LONG", "SHORT"])
    p_positions_db.add_argument("--status", choices=["open", "closed"])
    p_positions_db.add_argument("--symbol")
    p_positions_db.add_argument("--format", choices=["text", "json"], default="text")
    p_positions_db.set_defaults(func=cmd_paper_positions_db)

    # backtest
    p_backtest = sub.add_parser("backtest", help="Run historical backtest")
    p_backtest.add_argument("--start", required=True, help="Start date (YYYY-MM-DD)")
    p_backtest.add_argument("--end", required=True, help="End date (YYYY-MM-DD)")
    p_backtest.add_argument("--symbols", nargs="*", help="Optional symbol list (default: universe)")
    p_backtest.add_argument("--format", choices=["text", "json"], default="text")
    p_backtest.set_defaults(func=cmd_backtest)

    # config
    p_config = sub.add_parser("config", help="Configuration commands")
    config_sub = p_config.add_subparsers(dest="config_command", required=True)
    p_show = config_sub.add_parser(
        "show", help="Print current strategy configuration as readable YAML or JSON"
    )
    p_show.add_argument(
        "--format",
        choices=["text", "yaml", "json"],
        default="text",
        help="Output format: text/yaml (indented YAML, default) or json",
    )
    p_show.set_defaults(func=cmd_config_show)

    # health
    p_health = sub.add_parser("health", help="Show system health")
    p_health.add_argument("--format", choices=["text", "json"], default="text")
    p_health.set_defaults(func=cmd_health)

    # run-daily
    p_run = sub.add_parser("run-daily", help="Execute daily trading workflow")
    p_run.add_argument("--date", help="Trade date (YYYY-MM-DD)")
    p_run.add_argument("--force", action="store_true", help="Force re-execution of all stages")
    p_run.add_argument("--export-json", action="store_true", help="Export report JSON to data/cache/daily_reports")
    p_run.set_defaults(func=cmd_run_daily)

    # performance
    p_perf = sub.add_parser("performance", help="Portfolio performance report")
    p_perf.add_argument("--portfolio", default="primary-paper", help="Portfolio ID")
    p_perf.add_argument("--historical", action="store_true", help="Include historical metrics from recorded daily_equity history (empty if none)")
    p_perf.add_argument("--json", action="store_true", help="Output as JSON")
    p_perf.add_argument("--csv", action="store_true", help="Output as CSV")
    p_perf.add_argument("--format", choices=["text", "json", "csv"], default="text")
    p_perf.set_defaults(func=cmd_portfolio_performance)

    # strategy-performance
    p_sp = sub.add_parser("strategy-performance", help="Strategy-level performance attribution")
    p_sp.add_argument("--portfolio", default="primary-paper", help="Portfolio ID")
    p_sp.add_argument("--version", help="Strategy version")
    p_sp.add_argument("--json", action="store_true", help="Output as JSON")
    p_sp.add_argument("--csv", action="store_true", help="Output as CSV")
    p_sp.add_argument("--format", choices=["text", "json", "csv"], default="text")
    p_sp.set_defaults(func=cmd_strategy_performance)

    # scheduler
    p_sched = sub.add_parser("scheduler", help="Manage macOS launchd scheduler")
    sched_sub = p_sched.add_subparsers(dest="scheduler_command", required=True)

    p_install = sched_sub.add_parser("install", help="Install launchd job")
    p_install.add_argument("--hour", type=int, default=17, help="Hour to run (0-23)")
    p_install.add_argument("--minute", type=int, default=0, help="Minute to run (0-59)")
    p_install.set_defaults(func=cmd_scheduler)

    p_status = sched_sub.add_parser("status", help="Check scheduler status")
    p_status.set_defaults(func=cmd_scheduler)

    p_uninstall = sched_sub.add_parser("uninstall", help="Uninstall launchd job")
    p_uninstall.add_argument("--label", default="com.tradinganalyst.scheduler", help="Launchd label")
    p_uninstall.set_defaults(func=cmd_scheduler)

    p_run_now = sched_sub.add_parser("run-now", help="Run daily workflow immediately")
    p_run_now.set_defaults(func=cmd_scheduler)

    # experiment
    p_exp = sub.add_parser("experiment", help="Manage isolated experimental portfolios")
    exp_sub = p_exp.add_subparsers(dest="experiment_command", required=True)

    p_exp_create = exp_sub.add_parser("create", help="Create a new experimental portfolio")
    p_exp_create.add_argument("name", help="Experiment name")
    p_exp_create.add_argument("--description", help="Experiment description")
    p_exp_create.add_argument("--capital", type=float, default=500000.0, help="Initial capital (default: 500000)")
    p_exp_create.add_argument("--version", help="Strategy version (default: latest)")
    p_exp_create.add_argument("--portfolio", help="Portfolio ID (auto-generated if not provided)")
    p_exp_create.add_argument("--format", choices=["text", "json"], default="text")
    p_exp_create.set_defaults(func=cmd_experiment_create)

    p_exp_list = exp_sub.add_parser("list", help="List all experiments")
    p_exp_list.add_argument("--format", choices=["text", "json"], default="text")
    p_exp_list.set_defaults(func=cmd_experiment_list)

    p_exp_run = exp_sub.add_parser("run", help="Run an experiment")
    p_exp_run.add_argument("experiment_id", help="Experiment ID")
    p_exp_run.add_argument("--date", help="Run date (YYYY-MM-DD)")
    p_exp_run.add_argument("--capital", type=float, help="Override start capital")
    p_exp_run.add_argument("--overrides", help="JSON string of parameter overrides")
    p_exp_run.add_argument("--format", choices=["text", "json"], default="text")
    p_exp_run.set_defaults(func=cmd_experiment_run)

    p_exp_status = exp_sub.add_parser("status", help="Check experiment run status")
    p_exp_status.add_argument("experiment_id", help="Experiment ID")
    p_exp_status.add_argument("--run-id", help="Specific run ID")
    p_exp_status.add_argument("--format", choices=["text", "json"], default="text")
    p_exp_status.set_defaults(func=cmd_experiment_status)

    p_exp_report = exp_sub.add_parser("report", help="Generate experiment performance report")
    p_exp_report.add_argument("experiment_id", help="Experiment ID")
    p_exp_report.add_argument("--run-id", help="Specific run ID")
    p_exp_report.add_argument("--format", choices=["text", "json"], default="text")
    p_exp_report.set_defaults(func=cmd_experiment_report)

    p_exp_compare = exp_sub.add_parser("compare", help="Compare two experiments")
    p_exp_compare.add_argument("experiment_a", help="First experiment ID")
    p_exp_compare.add_argument("experiment_b", help="Second experiment ID")
    p_exp_compare.add_argument("--format", choices=["text", "json"], default="text")
    p_exp_compare.set_defaults(func=cmd_experiment_compare)

    # regime
    p_regime = sub.add_parser("regime", help="Market regime classification")
    regime_sub = p_regime.add_subparsers(dest="regime_command", required=True)

    p_regime_classify = regime_sub.add_parser("classify", help="Classify market regime")
    p_regime_classify.add_argument("--date", help="Scan date (YYYY-MM-DD)")
    p_regime_classify.add_argument("--symbols", nargs="*", help="Symbols to classify (default: universe)")
    p_regime_classify.add_argument("--format", choices=["text", "json"], default="text")
    p_regime_classify.set_defaults(func=cmd_regime)

    # diagnostics
    p_diag = sub.add_parser("diagnostics", help="Signal and rejection diagnostics")
    diag_sub = p_diag.add_subparsers(dest="diagnostics_command", required=True)

    p_diag_daily = diag_sub.add_parser("daily", help="Daily scan diagnostics")
    p_diag_daily.add_argument("--date", help="Scan date (YYYY-MM-DD)")
    p_diag_daily.add_argument("--format", choices=["text", "json"], default="text")
    p_diag_daily.set_defaults(func=cmd_diagnostics_daily)

    p_diag_symbol = diag_sub.add_parser("symbol", help="Diagnostics for a specific symbol")
    p_diag_symbol.add_argument("symbol", help="Symbol to diagnose")
    p_diag_symbol.add_argument("--date", help="Scan date (YYYY-MM-DD)")
    p_diag_symbol.add_argument("--format", choices=["text", "json"], default="text")
    p_diag_symbol.set_defaults(func=cmd_diagnostics_symbol)

    p_diag_rejections = diag_sub.add_parser("rejections", help="List rejected signals/orders")
    p_diag_rejections.add_argument("--format", choices=["text", "json"], default="text")
    p_diag_rejections.set_defaults(func=cmd_diagnostics_rejections)

    p_diag_signals = diag_sub.add_parser("signals", help="List signals by direction")
    p_diag_signals.add_argument("--direction", choices=["LONG", "SHORT"], required=True)
    p_diag_signals.add_argument("--format", choices=["text", "json"], default="text")
    p_diag_signals.set_defaults(func=cmd_diagnostics_signals)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
