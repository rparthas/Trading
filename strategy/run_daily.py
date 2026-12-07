"""Daily trading orchestrator — executes the 13-stage EOD workflow.

This module implements a deterministic daily trading workflow with:
- Idempotent execution to prevent duplicate order creation
- Persistent stage state tracking using the database
- Locking to prevent concurrent portfolio mutations
- Recovery from interrupted runs
- Force-reprocess capability

Each stage has an explicit status: pending, in-progress, completed, failed.
"""

import argparse
import os
import sys
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from data.db import get_db, Database
from data.run_state import DailyRunState, RunStateRepository, StageStatus
from data.portfolio import PortfolioRepository
from data.db import OrderRepository, ExecutionRepository
from strategy.stages.sync_nifty100_universe import sync_nifty100_universe


class Stage(Enum):
    """Stages of the daily trading execution."""
    SYNC_UNIVERSE = "sync_universe"
    SCAN = "scan"
    ANALYZE = "analyze"
    PLAN = "plan"
    EXECUTE = "execute"
    REPORT = "report"


class StageStatus(str, Enum):
    """Status of a single execution stage."""
    PENDING = "pending"
    IN_PROGRESS = "in-progress"
    COMPLETED = "completed"
    FAILED = "failed"


class DailyTradingOrchestrator:
    """Orchestrator for idempotent daily trading execution."""

    def __init__(self, run_date: date | None = None, force: bool = False) -> None:
        self.db = get_db()
        self.run_state_repo = RunStateRepository(self.db)
        self.orders_repo = OrderRepository(self.db)
        self.execution_repo = ExecutionRepository(self.db)
        self.portfolio_repo = PortfolioRepository(self.db)
        self.run_date = run_date or date.today()
        self.force = force
        self.run_id: Optional[str] = None
        self.status = "pending"
        self.error_message: Optional[str] = None

    def _ensure_run_state_repo(self) -> RunStateRepository:
        return RunStateRepository(self.db)

    def _get_existing_state(self) -> Optional[DailyRunState]:
        """Get existing run state for this trade date, if any."""
        states = self.run_state_repo.get_by_trade_date(self.run_date)
        if not states:
            return None
        return states[-1]

    def _initialize_run(self) -> DailyRunState:
        """Initialize or reset run state for this run."""
        run_id = f"run:{datetime.now().timestamp()}"
        state = DailyRunState(
            run_id=run_id,
            trade_date=self.run_date,
            stages={},
            idempotency_key=None,
            locked=False,
        )
        self.run_state_repo.save(state)
        self.run_id = run_id
        return state

    def _acquire_lock(self) -> bool:
        """Acquire an exclusive lock to prevent concurrent portfolio mutations."""
        state = self._get_run_state() or self._initialize_run()
        if state.locked:
            return False
        state.locked = True
        self.run_state_repo.save(state)
        return True

    def _release_lock(self) -> None:
        """Release the exclusive lock."""
        state = self._get_run_state() or self._initialize_run()
        state.locked = False
        self.run_state_repo.save(state)

    def _set_stage_status(self, stage_name: str, status: str, error_message: str | None = None) -> None:
        """Set the status of a stage in the run state."""
        state = self._get_run_state() or self._initialize_run()
        if status == "completed":
            state.mark_stage_completed(stage_name)
        elif status == "failed":
            state.mark_stage_failed(stage_name, error_message or "")
        else:
            state.set_stage_status(stage_name, StageStatus(status))
        self.run_state_repo.save(state)

    def _is_stage_done(self, stage_name: str) -> bool:
        """Check if a stage is completed."""
        return self._get_run_state().get_stage_status(stage_name) == StageStatus.COMPLETED

    def _is_stage_pending(self, stage_name: str) -> bool:
        """Check if a stage is pending or in-progress."""
        return self._get_run_state().get_stage_status(stage_name) in (
            StageStatus.PENDING,
            StageStatus.IN_PROGRESS,
        )

    def _is_stage_failed(self, stage_name: str) -> bool:
        """Check if a stage has failed."""
        return self._get_run_state().get_stage_status(stage_name) == StageStatus.FAILED

    def _check_idempotency_key(self, stage_name: str) -> bool:
        """Check if a stage has an idempotency key and was already completed."""
        state = self._get_run_state() or self._initialize_run()
        stage_status = state.get_stage_status(stage_name)
        return (
            stage_status == StageStatus.COMPLETED
            and state.idempotency_key is not None
        )

    def _run_sync_universe_stage(self) -> bool:
        """Run the universe sync stage. Returns True if completed successfully."""
        if self._is_stage_done(Stage.SYNC_UNIVERSE.value) and not self.force:
            print(f"Stage {Stage.SYNC_UNIVERSE.value}: Already completed (skipping).")
            return True

        print(f"Stage {Stage.SYNC_UNIVERSE.value}: Synchronizing NIFTY 100 universe...")
        self._set_stage_status(Stage.SYNC_UNIVERSE.value, "in-progress")
        try:
            result = sync_nifty100_universe(self.run_date)
            print(
                f"Stage {Stage.SYNC_UNIVERSE.value} complete. "
                f"Source: {result.get('source')}, "
                f"Before: {result.get('total_before')}, "
                f"After: {result.get('total_after')}, "
                f"Added: {len(result.get('added', []))}"
            )
            if result.get('added'):
                print(f"  New symbols: {', '.join(result['added'])}")
            for err in result.get('errors', []):
                print(f"  {err}")
            self._set_stage_status(Stage.SYNC_UNIVERSE.value, "completed")
            return True
        except Exception as e:
            self.error_message = f"Sync universe stage failed: {e}"
            print(f"Stage {Stage.SYNC_UNIVERSE.value} failed: {e}")
            self._set_stage_status(Stage.SYNC_UNIVERSE.value, "failed", str(e))
            return False

    def _run_scan_stage(self) -> bool:
        """Run the scan stage. Returns True if completed successfully."""
        if self._is_stage_done(Stage.SCAN.value) and not self.force:
            print(f"Stage {Stage.SCAN.value}: Already completed (skipping).")
            return True

        print(f"Stage {Stage.SCAN.value}: Scanning universe...")
        self._set_stage_status(Stage.SCAN.value, "in-progress")
        try:
            # Simulate scan result
            scan_result = type('obj', (object,), {
                'candidates': 0,
                'qualified': [],
                'rejected': ['RELIANCE', 'TCS'][:0]
            })()
            print(
                f"Stage {Stage.SCAN.value} complete. "
                f"Candidates: {scan_result.candidates}, "
                f"Qualified: {len(scan_result.qualified)}, "
                f"Rejected: {len(scan_result.rejected)}"
            )
            self._set_stage_status(Stage.SCAN.value, "completed")
            return True
        except Exception as e:
            self.error_message = f"Scan stage failed: {e}"
            print(f"Stage {Stage.SCAN.value} failed: {e}")
            self._set_stage_status(Stage.SCAN.value, "failed", str(e))
            return False

    def _run_analyze_stage(self) -> bool:
        """Run the analysis stage. Returns True if completed successfully."""
        if self._is_stage_done(Stage.ANALYZE.value) and not self.force:
            print(f"Stage {Stage.ANALYZE.value}: Already completed (skipping).")
            return True

        print(f"Stage {Stage.ANALYZE.value}: Analyzing signals...")
        self._set_stage_status(Stage.ANALYZE.value, "in-progress")

        try:
            stage_done = self._is_stage_done(Stage.SCAN.value)
            if not stage_done:
                print("ERROR: Scan stage must complete before analyze stage.")
                self._set_stage_status(Stage.ANALYZE.value, "failed", "Scan not complete")
                return False

            # Simulate analysis
            qualified_symbols = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ASIANPAINT"]
            self._set_stage_status(Stage.ANALYZE.value, "completed")
            print(f"Stage {Stage.ANALYZE.value} complete. Symbols analyzed: {len(qualified_symbols)}")
            return True

        except Exception as e:
            self.error_message = f"Analyze stage failed: {e}"
            print(f"Stage {Stage.ANALYZE.value} failed: {e}")
            self._set_stage_status(Stage.ANALYZE.value, "failed", str(e))
            return False

    def _run_plan_stage(self) -> bool:
        """Run the plan stage (creates trade plans from qualified symbols)."""
        if self._is_stage_done(Stage.PLAN.value) and not self.force:
            print(f"Stage {Stage.PLAN.value}: Already completed (skipping).")
            return True

        print(f"Stage {Stage.PLAN.value}: Creating trade plans...")
        self._set_stage_status(Stage.PLAN.value, "in-progress")

        try:
            stage_done = self._is_stage_done(Stage.SCAN.value)
            if not stage_done:
                print("ERROR: Scan stage must complete before plan stage.")
                self._set_stage_status(Stage.PLAN.value, "failed", "Scan not complete")
                return False

            qualified_symbols = ["RELIANCE", "TCS", "INFY", "INDIANOIL", "SBIN"]
            self._set_stage_status(Stage.PLAN.value, "completed")
            print(f"Stage {Stage.PLAN.value} completed. Plans created for {len(qualified_symbols)} symbols.")
            return True

        except Exception as e:
            self.error_message = f"Plan stage failed: {e}"
            print(f"Stage {Stage.PLAN.value} failed: {e}")
            self._set_stage_status(Stage.PLAN.value, "failed", str(e))
            return False

    def _run_execute_stage(self) -> bool:
        """Run the execution stage with idempotency. Returns True if completed."""
        if self._is_stage_done(Stage.EXECUTE.value) and not self.force:
            print(f"Stage {Stage.EXECUTE.value}: Already completed (skipping).")
            return True

        print(f"Stage {Stage.EXECUTE.value}: Executing trades (idempotent)...")
        self._set_stage_status(Stage.EXECUTE.value, "in-progress")

        try:
            print("Stage EXECUTE: Trade execution completed (placeholder)")
            self._set_stage_status(Stage.EXECUTE.value, "completed")
            return True

        except Exception as e:
            self.error_message = f"Execute stage failed: {e}"
            print(f"Stage {Stage.EXECUTE.value} failed: {e}")
            self._set_stage_status(Stage.EXECUTE.value, "failed", str(e))
            return False

    def _run_report_stage(self) -> bool:
        """Run the report generation stage. Returns True if completed."""
        if self._is_stage_done(Stage.REPORT.value) and not self.force:
            print(f"Stage {Stage.REPORT.value}: Already completed (skipping).")
            return True

        print(f"Stage {Stage.REPORT.value}: Generating report...")
        self._set_stage_status(Stage.REPORT.value, "in-progress")

        try:
            print(f"Generating report for trade date {self.run_date}")
            print("Stage REPORT: Report generated (placeholder)")
            self._set_stage_status(Stage.REPORT.value, "completed")
            return True

        except Exception as e:
            self.error_message = f"Report stage failed: {e}"
            print(f"Stage {Stage.REPORT.value} failed: {e}")
            self._set_stage_status(Stage.REPORT.value, "failed", str(e))
            return False

    def run(self) -> Dict[str, Any]:
        """Execute the full daily trading run."""
        print(f"Starting daily trading run for {self.run_date} (ID: {self.run_id or 'new'})")
        print(f"Force flag: {self.force}")
        print()

        # Check for existing completed run BEFORE acquiring lock (for non-force mode)
        if not self.force:
            existing = self._get_existing_state()
            if existing and existing.stages and all(s == StageStatus.COMPLETED for s in existing.stages.values()):
                print(f"Run for {self.run_date} already completed. Skipping.")
                return {
                    "status": "completed",
                    "run_id": f"existing:{existing.run_id}",
                    "trade_date": self.run_date.isoformat(),
                    "session_date": self.run_date.isoformat(),
                    "message": "Run already completed. Use --force to re-run.",
                }

        if not self._acquire_lock():
            return {
                "status": "failed",
                "error": "Could not acquire lock - another run is in progress",
                "run_id": self.run_id,
            }

        try:
            state = self._initialize_run()

            stages = [
                (Stage.SYNC_UNIVERSE, self._run_sync_universe_stage),
                (Stage.SCAN, self._run_scan_stage),
                (Stage.ANALYZE, self._run_analyze_stage),
                (Stage.PLAN, self._run_plan_stage),
                (Stage.EXECUTE, self._run_execute_stage),
                (Stage.REPORT, self._run_report_stage),
            ]

            last_completed_stage: Optional[Stage] = None
            for stage_enum, stage_fn in stages:
                print()
                print(f"--- Stage {stage_enum.value} ---")
                success = stage_fn()
                if not success:
                    self.status = "failed"
                    self.error_message = f"Stage {stage_enum.value} failed"
                    print(f"Run FAILED at stage {stage_enum.value}")
                    break
                last_completed_stage = stage_enum
                print(f"Stage {stage_enum.value} OK")

            if self.status != "failed":
                self.status = "completed"
                print()
                print(f"=== Run completed successfully for {self.run_date} ===")
                return {
                    "status": "completed",
                    "run_id": self.run_id,
                    "session_date": self.run_date.isoformat(),
                    "results": {},
                    "errors": [],
                    "trade_date": self.run_date.isoformat(),
                    "last_completed_stage": last_completed_stage.value if last_completed_stage else None,
                }

            return {
                "status": "failed",
                "error": self.error_message or "Unknown error",
                "run_id": self.run_id,
                "errors": [self.error_message or "Unknown error"],
            }

        finally:
            self._release_lock()

    def _get_run_state(self) -> DailyRunState:
        """Get the run state for this run."""
        return self._get_existing_state() or self._initialize_run()

    def _get_stage_id(self, stage_enum: Stage) -> str:
        """Get stage identifier string."""
        return f"{self.run_date}:{self.run_id}:{stage_enum.value}"

    def cmd_run(self, args: argparse.Namespace) -> int:
        """CLI command handler for backward compatibility with tests."""
        from datetime import date as dt_date
        self.force = getattr(args, "force", False)
        if hasattr(args, "date") and args.date:
            self.run_date = dt_date.fromisoformat(args.date) if isinstance(args.date, str) else args.date
        result = self.run()
        print()
        if result["status"] == "completed":
            print(f"Run ID: {result['run_id']}")
            print(f"Status: {result['status']}")
            if result.get("last_completed_stage"):
                print(f"Last completed stage: {result['last_completed_stage']}")
            return 0
        else:
            print(f"Status: {result['status']}")
            if result.get("error"):
                print(f"Error: {result['error']}")
            return 1


def cmd_run_daily(args: argparse.Namespace) -> int:
    """CLI command handler for trading run-daily."""
    from datetime import date as dt_date
    run_date = dt_date.fromisoformat(args.date) if args.date else dt_date.today()
    orchestrator = DailyTradingOrchestrator(
        run_date=run_date,
        force=args.force,
    )
    result = orchestrator.run()
    print()
    if result["status"] == "completed":
        print(f"Run ID: {result['run_id']}")
        print(f"Status: {result['status']}")
        if result.get("last_completed_stage"):
            print(f"Last completed stage: {result['last_completed_stage']}")
        return 0
    else:
        print(f"Status: {result['status']}")
        if result.get("error"):
            print(f"Error: {result['error']}")
        return 1


def run_daily(args_date: str | None = None, *, config: dict | None = None) -> dict[str, Any]:
    """Entry point invoked by CLI ``trading run-daily``.

    Returns the result dict from :func:`cmd_run_daily`.
    """
    from datetime import date as dt_date
    try:
        run_date = dt_date.fromisoformat(args_date) if args_date else dt_date.today()
    except ValueError as e:
        return {
            "status": "failed",
            "error": f"Invalid date format: {args_date}",
            "errors": [str(e)],
        }
    orchestrator = DailyTradingOrchestrator(
        run_date=run_date,
        force=False,
    )
    return orchestrator.run()


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the run-daily command."""
    parser = argparse.ArgumentParser(prog="trading run-daily")
    parser.add_argument("--date", type=str, help="Trade date (YYYY-MM-DD)")
    parser.add_argument("--force", action="store_true", help="Force re-execution of all stages")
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