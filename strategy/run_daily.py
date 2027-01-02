"""Daily trading orchestrator — executes the 13-stage EOD workflow.

This wires the explicit stages in :mod:`strategy.stages` into a single
deterministic daily run with:

- Idempotent execution to prevent duplicate order creation
- Persistent stage state tracking using the database
- Locking to prevent concurrent portfolio mutations
- Recovery from interrupted runs
- Force-reprocess capability

Each stage has an explicit status: pending, in-progress, completed, failed.

The 13 stages are:

1. determine_latest_nse_session
2. fetch_missing_market_data
3. validate_universe
4. evaluate_pending_orders   (also fills due orders at the session open)
5. refresh_positions
6. evaluate_new_positions
7. run_nifty100_scan
8. generate_candidates
9. apply_risk_constraints
10. generate_paper_orders
11. persist_decisions
12. calculate_equity
13. generate_daily_report
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Optional

from config import load_strategy
from data.db import get_db
from data.loader import get_loader
from data.run_state import DailyRunState, RunStateRepository, StageStatus
from strategy.stages.apply_risk_constraints import apply_risk_constraints
from strategy.stages.calculate_equity import calculate_portfolio_equity
from strategy.stages.determine_latest_nse_session import determine_latest_nse_session
from strategy.stages.evaluate_new_positions import evaluate_new_positions
from strategy.stages.evaluate_pending_orders import evaluate_pending_orders
from strategy.stages.fetch_missing_market_data import fetch_missing_market_data
from strategy.stages.generate_candidates import generate_candidates
from strategy.stages.generate_daily_report import generate_daily_report
from strategy.stages.generate_paper_orders import generate_paper_orders
from strategy.stages.persist_decisions import persist_decisions
from strategy.stages.refresh_positions import refresh_positions
from strategy.stages.run_nifty100_scan import run_nifty100_scan
from strategy.stages.validate_universe import validate_universe

PORTFOLIO_ID = "primary-paper"

# (stage display name, run-state key, method name)
STAGE_ORDER: tuple[tuple[str, str, str], ...] = (
    ("session", "determine_latest_nse_session", "_run_determine_session_stage"),
    ("data fetch", "fetch_missing_market_data", "_run_fetch_data_stage"),
    ("universe validation", "validate_universe", "_run_validate_universe_stage"),
    ("pending orders", "evaluate_pending_orders", "_run_evaluate_pending_stage"),
    ("refresh positions", "refresh_positions", "_run_refresh_positions_stage"),
    ("new positions", "evaluate_new_positions", "_run_evaluate_new_positions_stage"),
    ("scan", "run_nifty100_scan", "_run_scan_stage"),
    ("candidates", "generate_candidates", "_run_generate_candidates_stage"),
    ("risk constraints", "apply_risk_constraints", "_run_risk_constraints_stage"),
    ("paper orders", "generate_paper_orders", "_run_generate_orders_stage"),
    ("persist decisions", "persist_decisions", "_run_persist_decisions_stage"),
    ("equity", "calculate_equity", "_run_equity_stage"),
    ("report", "generate_daily_report", "_run_report_stage"),
)

STAGE_KEYS = tuple(key for _, key, _ in STAGE_ORDER)


class DailyTradingOrchestrator:
    """Orchestrator for idempotent daily trading execution."""

    def __init__(
        self,
        run_date: date | None = None,
        force: bool = False,
        *,
        config: dict | None = None,
        loader: Any | None = None,
        symbols: list[str] | None = None,
        export_json: bool = False,
    ) -> None:
        self.db = get_db()
        self.run_state_repo = RunStateRepository(self.db)
        self.run_date = run_date or date.today()
        self.force = force
        self.export_json = export_json
        self.config = config
        self._loader = loader
        self.symbols = symbols
        self.run_id: Optional[str] = None
        self.status = "pending"
        self.error_message: Optional[str] = None

        self.session_date: date = self.run_date
        self._state: Optional[DailyRunState] = None
        self._stage_results: dict[str, Any] = {}
        self._cfg: dict = {}
        self._loader_instance: Any = None

    # ------------------------------------------------------------------
    # Run-state helpers
    # ------------------------------------------------------------------

    def _get_existing_state(self) -> Optional[DailyRunState]:
        states = self.run_state_repo.get_by_trade_date(self.run_date)
        if not states:
            return None
        # Prefer the most recently updated run.
        states.sort(key=lambda s: (s.updated_at, s.run_id))
        return states[-1]

    def _initialize_run(self) -> DailyRunState:
        if self._state is not None:
            return self._state
        run_id = f"run:{datetime.now().timestamp()}"
        state = DailyRunState(
            run_id=run_id,
            trade_date=self.run_date,
            stages={},
            idempotency_key=None,
            locked=False,
        )
        self.run_state_repo.save(state)
        self._state = state
        self.run_id = run_id
        return state

    def _get_run_state(self) -> DailyRunState:
        if self._state is not None:
            return self._state
        existing = self._get_existing_state()
        if existing is not None:
            self._state = existing
            self.run_id = existing.run_id
            return existing
        return self._initialize_run()

    def _set_stage_status(self, stage_name: str, status: str, error_message: str | None = None) -> None:
        state = self._get_run_state()
        if status == "completed":
            state.mark_stage_completed(stage_name)
        elif status == "failed":
            state.mark_stage_failed(stage_name, error_message or "")
        else:
            state.set_stage_status(stage_name, StageStatus(status))
        self.run_state_repo.save(state)

    def _is_stage_done(self, stage_name: str) -> bool:
        return self._get_run_state().get_stage_status(stage_name) == StageStatus.COMPLETED

    def _all_stages_complete(self, state: DailyRunState) -> bool:
        return all(
            state.get_stage_status(name) == StageStatus.COMPLETED
            for name in STAGE_KEYS
        )

    def _acquire_lock(self) -> bool:
        state = self._get_run_state()
        if state.locked:
            return False
        state.locked = True
        self.run_state_repo.save(state)
        return True

    def _release_lock(self) -> None:
        state = self._get_run_state()
        state.locked = False
        self.run_state_repo.save(state)

    # ------------------------------------------------------------------
    # Stage execution
    # ------------------------------------------------------------------

    def _execute(self, display: str, key: str, fn: Callable[[], Any]) -> bool:
        state_name = key
        print(f"Stage {display}: running...")
        self._set_stage_status(state_name, "in-progress")
        try:
            output = fn()
        except Exception as exc:  # noqa: BLE001
            self.error_message = f"Stage {display} failed: {exc}"
            print(f"Stage {display} failed: {exc}")
            self._set_stage_status(state_name, "failed", str(exc))
            return False
        self._stage_results[f"stage{STAGE_KEYS.index(key) + 1}_{key}"] = output
        if isinstance(output, dict) and output.get("failed"):
            errors = output.get("errors") or []
            self.error_message = f"Stage {display} failed: {errors}"
            self._set_stage_status(state_name, "failed", self.error_message)
            return False
        self._set_stage_status(state_name, "completed")
        print(f"Stage {display} OK")
        return True

    def _ensure_portfolio(self) -> None:
        """Create the primary paper portfolio and seed it if missing."""
        from data.portfolio import PortfolioAccount

        capital = self._cfg.get("risk", {}).get("account_size")
        initial = Decimal(str(capital)) if capital else None
        PortfolioAccount(PORTFOLIO_ID, initial_capital=initial)

    # Backward-compatible stage method: the existing failure-injection test
    # patches ``_run_scan_stage``.
    def _run_scan_stage(self) -> bool:
        validation = self._stage_results.get("stage3_validate_universe", {})
        scan_symbols = validation.get("valid_symbols")
        symbols_to_scan = scan_symbols if self.symbols is None else [s for s in self.symbols if s in scan_symbols]
        if not symbols_to_scan:
            return self._execute("scan", "run_nifty100_scan", lambda: {
                "scan_result": None, "candidates_count": 0, "qualified_count": 0,
                "rejected_count": 0, "no_pattern_count": 0,
            })
        return self._execute("scan", "run_nifty100_scan", lambda: run_nifty100_scan(
            self.session_date,
            cfg=self._cfg,
            symbols=symbols_to_scan,
            loader=self._loader_instance,
        ))

    def _run_determine_session_stage(self) -> bool:
        return self._execute("session", "determine_latest_nse_session",
                             lambda: {"latest_nse_session": self._resolve_session()})

    def _resolve_session(self) -> str:
        self.session_date = determine_latest_nse_session(self.run_date)
        return self.session_date.isoformat()

    def _run_fetch_data_stage(self) -> bool:
        return self._execute("data fetch", "fetch_missing_market_data", lambda: fetch_missing_market_data(
            self.session_date, symbols=self.symbols, cfg=self._cfg, loader=self._loader_instance))

    def _run_validate_universe_stage(self) -> bool:
        return self._execute("universe validation", "validate_universe", lambda: validate_universe(
            self.session_date, symbols=self.symbols, cfg=self._cfg, loader=self._loader_instance))

    def _run_evaluate_pending_stage(self) -> bool:
        return self._execute("pending orders", "evaluate_pending_orders", lambda: evaluate_pending_orders(
            self.session_date, cfg=self._cfg, loader=self._loader_instance, portfolio_id=PORTFOLIO_ID))

    def _run_refresh_positions_stage(self) -> bool:
        return self._execute("refresh positions", "refresh_positions", lambda: refresh_positions(
            self.session_date, loader=self._loader_instance))

    def _run_evaluate_new_positions_stage(self) -> bool:
        return self._execute("new positions", "evaluate_new_positions", lambda: evaluate_new_positions(
            self.session_date, loader=self._loader_instance))

    def _run_generate_candidates_stage(self) -> bool:
        scan_result = self._stage_results.get("stage7_run_nifty100_scan", {}).get("scan_result")
        return self._execute("candidates", "generate_candidates", lambda: generate_candidates(scan_result))

    def _run_risk_constraints_stage(self) -> bool:
        candidates = self._stage_results.get("stage8_generate_candidates", {}).get("candidates", [])
        self._ensure_portfolio()
        return self._execute("risk constraints", "apply_risk_constraints", lambda: apply_risk_constraints(
            candidates, self.session_date, cfg=self._cfg, portfolio_id=PORTFOLIO_ID))

    def _run_generate_orders_stage(self) -> bool:
        filtered = self._stage_results.get("stage9_apply_risk_constraints", {}).get(
            "candidates_after_risk", [])
        return self._execute("paper orders", "generate_paper_orders", lambda: generate_paper_orders(
            filtered, self.session_date, cfg=self._cfg, portfolio_id=PORTFOLIO_ID))

    def _run_persist_decisions_stage(self) -> bool:
        scan_result = self._stage_results.get("stage7_run_nifty100_scan", {}).get("scan_result")
        return self._execute("persist decisions", "persist_decisions", lambda: persist_decisions(
            self.session_date,
            scan_result,
            strategy_version=str(self._cfg.get("version", "1.0.0")),
            config_snapshot=json.dumps(self._cfg, default=str),
        ))

    def _run_equity_stage(self) -> bool:
        return self._execute("equity", "calculate_equity", lambda: calculate_portfolio_equity(
            self.session_date, cfg=self._cfg, loader=self._loader_instance))

    def _run_report_stage(self) -> bool:
        run_id = self._stage_results.get("stage11_persist_decisions", {}).get("run_id")
        return self._execute("report", "generate_daily_report", lambda: generate_daily_report(
            self.session_date, self._stage_results, cfg=self._cfg, run_id=run_id,
            export_json=self.export_json))

    def _stage_method(self, method_name: str) -> Callable[[], bool]:
        return getattr(self, method_name)  # type: ignore[no-any-return]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self) -> dict[str, Any]:
        """Execute the full daily trading run."""
        self._cfg = self.config or load_strategy()
        self._loader_instance = self._loader or get_loader()

        existing = self._get_existing_state()
        if existing is not None:
            self._state = existing
            self.run_id = existing.run_id

        print(f"Starting daily trading run for {self.run_date} (ID: {self.run_id or 'new'})")
        print(f"Force flag: {self.force}")
        print()

        if not self.force and self._state is not None and self._all_stages_complete(self._state):
            print(f"Run for {self.run_date} already completed. Skipping.")
            return {
                "status": "completed",
                "run_id": f"existing:{self._state.run_id}",
                "trade_date": self.run_date.isoformat(),
                "session_date": self.session_date.isoformat(),
                "results": {},
                "errors": [],
                "message": "Run already completed. Use --force to re-run.",
            }

        if self._state is None:
            self._state = self._initialize_run()
        else:
            self.run_id = self._state.run_id

        if not self._acquire_lock():
            return {
                "status": "failed",
                "error": "Could not acquire lock - another run is in progress",
                "run_id": self.run_id,
                "errors": ["Could not acquire lock - another run is in progress"],
            }

        try:
            # Load the canonical journal into the process cache at run start.
            from paper.journal import load_journal
            load_journal()
            last_completed: Optional[str] = None
            for display, key, method_name in STAGE_ORDER:
                print(f"--- Stage {display} ---")
                success = self._stage_method(method_name)()
                if not success:
                    self.status = "failed"
                    return {
                        "status": "failed",
                        "error": self.error_message or f"Stage {display} failed",
                        "errors": [self.error_message or f"Stage {display} failed"],
                        "run_id": self.run_id,
                        "trade_date": self.run_date.isoformat(),
                        "session_date": self.session_date.isoformat(),
                    }
                last_completed = key

            self.status = "completed"
            report = self._stage_results.get("stage13_generate_daily_report", {})
            report_path = report.get("report_path")
            results = self._public_results(report_path)

            print()
            print(f"=== Run completed successfully for {self.run_date} ===")
            return {
                "status": "completed",
                "run_id": self.run_id,
                "trade_date": self.run_date.isoformat(),
                "session_date": self.session_date.isoformat(),
                "results": results,
                "errors": [],
                "report_path": report_path,
                "report": {k: report.get(k) for k in ("run_id", "session_date", "generated_at", "strategy_version", "storage", "report_path")},
                "last_completed_stage": last_completed,
            }
        finally:
            try:
                from paper.journal import load_journal_from_db, save_journal_to_db
                # Stages update SQLite as they run. Re-read before final save so
                # interrupted runs cannot overwrite newer committed state with a
                # stale in-memory snapshot.
                save_journal_to_db(load_journal_from_db())
            finally:
                self._release_lock()

    def _public_results(self, report_path: str | None) -> dict[str, Any]:
        """Build a compact, JSON-safe summary of the run."""
        s4 = self._stage_results.get("stage4_evaluate_pending_orders", {})
        s7 = self._stage_results.get("stage7_run_nifty100_scan", {})
        s9 = self._stage_results.get("stage9_apply_risk_constraints", {})
        s10 = self._stage_results.get("stage10_generate_paper_orders", {})
        s12 = self._stage_results.get("stage12_calculate_equity", {})
        return {
            "session_date": self.session_date.isoformat(),
            "filled": s4.get("filled", []),
            "trades": s4.get("transactions", []),
            "scan": {
                "candidates": s7.get("candidates_count", 0),
                "qualified": s7.get("qualified_count", 0),
                "rejected": s7.get("rejected_count", 0),
                "no_pattern": s7.get("no_pattern_count", 0),
            },
            "risk": {
                "kept": s9.get("kept_count", 0),
                "removed": s9.get("removed_count", 0),
            },
            "orders": s10.get("orders", []),
            "next_session_open": str(s10.get("next_session_open")) if s10.get("next_session_open") else None,
            "equity": s12.get("overall", {}),
            "report_path": report_path,
        }

    def cmd_run(self, args: argparse.Namespace) -> int:
        """CLI command handler for backward compatibility with tests."""
        self.force = getattr(args, "force", False)
        if hasattr(args, "date") and args.date:
            self.run_date = (
                date.fromisoformat(args.date) if isinstance(args.date, str) else args.date
            )
        result = self.run()
        _print_run_summary(result)
        return 0 if result["status"] == "completed" else 1


def _print_run_summary(result: dict[str, Any]) -> None:
    print()
    print(f"Status: {result['status']}")
    if result.get("run_id"):
        print(f"Run ID: {result['run_id']}")
    if result.get("session_date"):
        print(f"Session date: {result['session_date']}")

    results = result.get("results") or {}
    scan = results.get("scan")
    if scan:
        print(
            f"Scan: {scan.get('candidates', 0)} candidates | "
            f"{scan.get('qualified', 0)} qualified | "
            f"{scan.get('rejected', 0)} rejected"
        )

    filled = results.get("filled") or []
    if filled:
        print(f"Filled this session ({len(filled)}):")
        for f in filled:
            print(
                f"  {f.get('symbol', '-'):12s} {f.get('direction', ''):5s} "
                f"{f.get('shares', 0):>4} @ {f.get('fill_price', 0)}"
            )

    trades = results.get("trades") or []
    if trades:
        print(f"Trades recorded ({len(trades)}):")
        for t in trades:
            print(
                f"  {t.get('type', '-'):5s} {t.get('symbol', '-'):12s} "
                f"{t.get('quantity', 0):>4} amount={t.get('amount')}"
            )

    orders = results.get("orders") or []
    if orders:
        print(f"Orders queued for {results.get('next_session_open')} ({len(orders)}):")
        for o in orders:
            print(
                f"  {o.get('symbol', '-'):12s} {o.get('direction', ''):5s} "
                f"{o.get('shares', 0):>4} entry={o.get('entry')} "
                f"stop={o.get('stop')} target={o.get('target')}"
            )

    if result.get("report_path"):
        print(f"Report: {result['report_path']}")
    if result.get("last_completed_stage"):
        print(f"Last completed stage: {result['last_completed_stage']}")
    if result.get("error"):
        print(f"Error: {result['error']}")


def cmd_run_daily(args: argparse.Namespace) -> int:
    """CLI command handler for trading run-daily."""
    run_date = date.fromisoformat(args.date) if args.date else date.today()
    orchestrator = DailyTradingOrchestrator(
        run_date=run_date,
        force=args.force,
        export_json=getattr(args, "export_json", False),
    )
    result = orchestrator.run()
    _print_run_summary(result)
    return 0 if result["status"] == "completed" else 1


def run_daily(args_date: str | None = None, *, config: dict | None = None) -> dict[str, Any]:
    """Entry point invoked by CLI ``trading run-daily``."""
    try:
        run_date = date.fromisoformat(args_date) if args_date else date.today()
    except ValueError as e:
        return {
            "status": "failed",
            "error": f"Invalid date format: {args_date}",
            "errors": [str(e)],
        }
    orchestrator = DailyTradingOrchestrator(
        run_date=run_date,
        force=False,
        config=config,
    )
    return orchestrator.run()


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the run-daily command."""
    parser = argparse.ArgumentParser(prog="trading run-daily")
    parser.add_argument("--date", type=str, help="Trade date (YYYY-MM-DD)")
    parser.add_argument("--force", action="store_true", help="Force re-execution of all stages")
    parser.add_argument("--export-json", action="store_true", help="Also export the report JSON to data/cache/daily_reports")
    parser.set_defaults(func=cmd_run_daily)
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
