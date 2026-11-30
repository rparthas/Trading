"""Trading Analyst Agent — unified CLI entry point.

Commands:
    trading init
    trading scan [--date YYYY-MM-DD] [--verbose]
    trading analyze SYMBOL [--date YYYY-MM-DD]
    trading paper status
    trading paper positions [--direction LONG|SHORT] [--status CLOSED]
    trading paper refresh [--date YYYY-MM-DD]
    trading backtest --start YYYY-MM-DD --end YYYY-MM-DD [--symbols A B ...]
    trading config show
    trading health
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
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


def cmd_paper_status(args: argparse.Namespace) -> int:
    from paper.journal import load_journal
    from paper.positions import paper_open_entries, split_journal_entries

    entries = load_journal()
    paper_entries, manual_entries = split_journal_entries(entries)
    open_positions = paper_open_entries(paper_entries)
    closed_positions = [e for e in paper_entries if e.get("status") == "closed"]
    if args.format == "json":
        _print_json({
            "paper_total": len(paper_entries),
            "open": len(open_positions),
            "closed": len(closed_positions),
            "manual": len(manual_entries),
        })
    else:
        print(f"Paper positions: {len(open_positions)} open, {len(closed_positions)} closed")
        print(f"Manual journal entries: {len(manual_entries)}")
    return 0


def cmd_paper_positions(args: argparse.Namespace) -> int:
    from paper.journal import load_journal

    entries = load_journal()
    if args.status == "CLOSED":
        filtered = [e for e in entries if e.get("status") == "closed"]
    elif args.status == "OPEN":
        filtered = [e for e in entries if e.get("status") == "open"]
    else:
        filtered = entries
    if args.direction:
        filtered = [e for e in filtered if e.get("direction", "").upper() == args.direction.upper()]

    if args.format == "json":
        _print_json(filtered)
        return 0

    if not filtered:
        print("No matching positions.")
        return 0
    for e in filtered:
        mark = e.get("mark_price", e.get("exit_price", e.get("entry")))
        print(f"{e.get('id', '-')[:8]:8s}  {e.get('symbol', '-'):12s} "
              f"{e.get('direction', '-'):5s}  {e.get('status', '-'):6s}  "
              f"entry={e.get('entry')}  mark={mark}  pnl={e.get('pnl', e.get('unrealized_pnl', '-'))}")
    return 0


def cmd_paper_refresh(args: argparse.Namespace) -> int:
    from paper.journal import load_journal
    from paper.positions import refresh_paper_entries

    as_of = _resolve_date(args.date) if args.date else date.today()
    entries = load_journal()
    updated = refresh_paper_entries(entries, as_of=as_of)
    if args.format == "json":
        _print_json(updated)
    else:
        print(f"Refreshed {len(updated)} entries as of {as_of}.")
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    from backtest.engine import run_backtest
    from backtest.reports import print_summary, save_report
    from config import load_strategy, load_universe
    from data.loader import load_ohlcv

    cfg = load_strategy()
    symbols = args.symbols or load_universe()
    try:
        start = date.fromisoformat(args.start)
        end = date.fromisoformat(args.end)
    except ValueError as exc:
        print(f"ERROR: invalid date: {exc}", file=sys.stderr)
        return 2

    result = run_backtest(symbols, start, end, cfg, loader=load_ohlcv)
    if args.format == "json":
        _print_json(result)
    else:
        print_summary(result)
    try:
        equity_path, trades_path = save_report(result)
        print(f"Equity curve saved to {equity_path}")
        print(f"Trades log saved to {trades_path}")
    except Exception:  # noqa: BLE001 — report persistence must not fail the run
        pass
    return 0


def cmd_config_show(args: argparse.Namespace) -> int:
    from config import load_strategy

    cfg = load_strategy()
    if args.format == "json":
        _print_json(cfg)
    else:
        for key, value in cfg.items():
            print(f"{key}: {value if not isinstance(value, dict) else '[...]':}")
    return 0


def cmd_health(args: argparse.Namespace) -> int:
    checks: dict[str, object] = {}
    checks["config"] = True
    try:
        from config import load_strategy

        cfg = load_strategy()
        checks["strategy_version"] = cfg.get("version", "unknown")
        checks["universe"] = cfg.get("universe", {}).get("type", "nifty100")
    except Exception as exc:  # noqa: BLE001
        checks["config"] = False
        checks["error"] = str(exc)

    journal = PROJECT_ROOT / "data" / "journal" / "trades.json"
    checks["journal_exists"] = journal.exists()
    checks["journal_path"] = str(journal.relative_to(PROJECT_ROOT))

    if args.format == "json":
        _print_json(checks)
    else:
        print(f"Config: {'OK' if checks.get('config') else 'FAIL'}")
        if checks.get("error"):
            print(f"  {checks['error']}")
        print(f"Strategy version: {checks.get('strategy_version', '?')}")
        print(f"Universe: {checks.get('universe', '?')}")
        print(f"Journal: {'present' if checks.get('journal_exists') else 'absent (run trading init)'}")
    return 0 if checks.get("config") else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="trading", description="Trading Analyst Agent CLI")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize local data directories")
    p_init.add_argument("--format", choices=["text", "json"], default="text")
    p_init.set_defaults(func=cmd_init)

    p_scan = sub.add_parser("scan", help="Scan the universe for trade setups")
    p_scan.add_argument("--date", help="Scan date (YYYY-MM-DD)")
    p_scan.add_argument("--verbose", "-v", action="store_true", help="Show funnel report")
    p_scan.add_argument("--format", choices=["text", "json"], default="text")
    p_scan.set_defaults(func=cmd_scan)

    p_analyze = sub.add_parser("analyze", help="Analyze a single symbol")
    p_analyze.add_argument("symbol", help="NSE symbol, e.g. RELIANCE")
    p_analyze.add_argument("--date", help="Scan date (YYYY-MM-DD)")
    p_analyze.add_argument("--format", choices=["text", "json"], default="text")
    p_analyze.set_defaults(func=cmd_analyze)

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

    p_backtest = sub.add_parser("backtest", help="Run historical backtest")
    p_backtest.add_argument("--start", required=True, help="Start date (YYYY-MM-DD)")
    p_backtest.add_argument("--end", required=True, help="End date (YYYY-MM-DD)")
    p_backtest.add_argument("--symbols", nargs="*", help="Optional symbol list (default: universe)")
    p_backtest.add_argument("--format", choices=["text", "json"], default="text")
    p_backtest.set_defaults(func=cmd_backtest)

    p_config = sub.add_parser("config", help="Configuration commands")
    config_sub = p_config.add_subparsers(dest="config_command", required=True)
    p_show = config_sub.add_parser("show", help="Print current strategy configuration")
    p_show.add_argument("--format", choices=["text", "json"], default="text")
    p_show.set_defaults(func=cmd_config_show)

    p_health = sub.add_parser("health", help="Show system health")
    p_health.add_argument("--format", choices=["text", "json"], default="text")
    p_health.set_defaults(func=cmd_health)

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