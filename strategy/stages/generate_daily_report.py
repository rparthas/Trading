"""Stage 13 — Generate daily research report.

Aggregates the outputs of all prior stages into a single JSON report
stored under ``data/cache/daily_report/YYYY-MM-DD.json``.  The report is
deterministic given the same stage outputs and can be consumed by
downstream consumers (notebooks, dashboards, alerts).
"""

from datetime import date, datetime
from pathlib import Path
from typing import Any
import json
import uuid
from data.db import get_db


PROJECT_ROOT = Path(__file__).parent.parent.parent
REPORT_DIR = PROJECT_ROOT / "data" / "cache" / "daily_reports"


def generate_daily_report(
    session_date: date,
    stage_results: dict[str, Any],
    *,
    cfg: dict | None = None,
    run_id: str | None = None,
    export_json: bool = False,
) -> dict[str, Any]:
    """Generate and persist a daily research report.

    Parameters
    ----------
    session_date:
        The trading session date.
    stage_results:
        Dictionary mapping stage keys to their output dicts (as returned
        by each stage function).
    cfg:
        Optional strategy configuration (used for version metadata).

    Returns
    -------
    dict
        ``{
            "report_path": str,
            "session_date": date.isoformat(),
            "summary": {...},
        }``
    """
    summary = _build_summary(session_date, stage_results, cfg)
    report_id = run_id or str(uuid.uuid4())
    get_db().init_schema()
    get_db().save_daily_report(
        report_id, session_date.isoformat(), summary["generated_at"],
        summary["strategy_version"], summary,
    )
    report_path = _write_report(session_date, summary) if export_json else None

    try:
        display_path = str(report_path.relative_to(PROJECT_ROOT)) if report_path else None
    except ValueError:
        # Report directory may be redirected outside the project (e.g. in tests).
        display_path = str(report_path) if report_path else None

    return {
        "session_date": session_date.isoformat(),
        "run_id": report_id,
        "generated_at": summary["generated_at"],
        "strategy_version": summary["strategy_version"],
        "report_path": display_path,
        "storage": "sqlite",
        "summary": summary,
    }


def _build_summary(
    session_date: date,
    stage_results: dict[str, Any],
    cfg: dict | None,
) -> dict[str, Any]:
    """Construct a concise, deterministic summary from stage outputs."""
    summary: dict[str, Any] = {
        "session_date": session_date.isoformat(),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "strategy_version": (cfg or {}).get("version", "unknown"),
        "stages": {},
    }

    # Stage 1: latest NSE session
    s1 = stage_results.get("stage1_determine_latest_nse_session", {})
    summary["stages"]["1_latest_nse_session"] = s1.get("latest_nse_session")

    # Stage 2: data fetch
    s2 = stage_results.get("stage2_fetch_missing_market_data", {})
    summary["stages"]["2_data_fetch"] = {
        "symbols_requested": len(s2.get("data", {})),
        "symbols_fetched": len(s2.get("fetched", [])),
        "errors": len(s2.get("errors", [])),
    }

    # Stage 3: universe validation
    s3 = stage_results.get("stage3_validate_universe", {})
    summary["stages"]["3_universe_validation"] = {
        "valid": s3.get("valid"),
        "valid_symbols": len(s3.get("valid_symbols", [])),
        "missing_symbols": len(s3.get("missing_symbols", [])),
        "data_quality_issues": len(s3.get("data_quality_issues", [])),
    }

    # Stage 4: pending orders (evaluated + filled)
    s4 = stage_results.get("stage4_evaluate_pending_orders", {})
    summary["stages"]["4_pending_orders"] = {
        "evaluated": s4.get("evaluated", 0),
        "cancelled": sum(1 for o in s4.get("pending_orders", []) if o.get("action") == "cancel"),
        "filled": len(s4.get("filled", [])),
        "kept": sum(1 for o in s4.get("pending_orders", []) if o.get("action") == "keep"),
    }

    # Stage 5: refresh positions
    s5 = stage_results.get("stage5_refresh_positions", {})
    summary["stages"]["5_refresh_positions"] = {
        "refreshed_count": s5.get("refreshed_count", 0),
    }

    # Stage 6: new positions same-session exit
    s6 = stage_results.get("stage6_evaluate_new_positions", {})
    summary["stages"]["6_same_session_exit"] = {
        "evaluated": s6.get("evaluated", 0),
        "exited": len(s6.get("exited", [])),
        "kept_open": len(s6.get("kept", [])),
    }

    # Stage 7: NIFTY 100 scan
    s7 = stage_results.get("stage7_run_nifty100_scan", {})
    summary["stages"]["7_nifty100_scan"] = {
        "candidates_count": s7.get("candidates_count", 0),
        "qualified_count": s7.get("qualified_count", 0),
        "rejected_count": s7.get("rejected_count", 0),
        "no_pattern_count": s7.get("no_pattern_count", 0),
    }

    # Stage 8: candidates
    s8 = stage_results.get("stage8_generate_candidates", {})
    summary["stages"]["8_candidates"] = {
        "total": s8.get("count", 0),
        "long": len(s8.get("long_candidates", [])),
        "short": len(s8.get("short_candidates", [])),
    }

    # Stage 9: risk constraints
    s9 = stage_results.get("stage9_apply_risk_constraints", {})
    summary["stages"]["9_risk_constraints"] = {
        "kept": s9.get("kept_count", 0),
        "removed": s9.get("removed_count", 0),
    }

    # Stage 10: paper orders
    s10 = stage_results.get("stage10_generate_paper_orders", {})
    summary["stages"]["10_paper_orders"] = {
        "generated": s10.get("generated_count", 0),
        "next_session_open": s10.get("next_session_open"),
        "orders": s10.get("orders", []),
    }

    # Trading activity: fills this session + orders queued for next session.
    summary["trading_activity"] = {
        "filled": s4.get("filled", []),
        "trades": s4.get("transactions", []),
        "orders_generated": s10.get("orders", []),
    }

    # Stage 11: persist
    s11 = stage_results.get("stage11_persist_decisions", {})
    summary["stages"]["11_persist"] = {
        "run_id": s11.get("run_id"),
        "scan_rows": s11.get("recorded_scan_rows"),
    }

    # Stage 12: equity
    s12 = stage_results.get("stage12_calculate_equity", {})
    overall = s12.get("overall", {})
    summary["stages"]["12_equity"] = {
        "total_equity": overall.get("total_equity"),
        "realized_pnl": overall.get("realized_pnl"),
        "unrealized_pnl": overall.get("unrealized_pnl"),
        "gross_exposure": overall.get("gross_exposure"),
        "net_exposure": overall.get("net_exposure"),
    }

    return summary


def _write_report(session_date: date, summary: dict[str, Any]) -> Path:
    """Write the summary JSON to the daily reports directory."""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORT_DIR / f"daily_report_{session_date.isoformat()}.json"
    path.write_text(json.dumps(summary, indent=2, default=str))
    return path
