"""Stage 11 — Persist decisions / metadata.

Records the daily run metadata to the database: a ``trading_runs`` row,
per‑symbol ``scan_results`` rows, and any gate ``signal_evaluations``
captured during scanning.  Idempotency is achieved by recording once per
run; re‑runs create new runs rather than duplicating existing scan rows
unless explicitly configured to reprocess.
"""

from datetime import date
from typing import Any

from data.db import (
    DetectorObservationRepository,
    ScanResultRepository,
    SignalEvaluationRepository,
    TradingRunRepository,
    get_db,
)
from patterns.schema import PatternSchema


def persist_decisions(
    session_date: date,
    scan_result: Any | None = None,
    gate_evaluations: list[dict[str, Any]] | None = None,
    *,
    strategy_version: str | None = None,
    config_snapshot: str | None = None,
) -> dict[str, Any]:
    """Persist run decisions and metadata.

    Parameters
    ----------
    session_date:
        Trading session date.
    scan_result:
        Optional ``ScanResult`` from stage 7.  Qualified / rejected /
        no‑pattern results are recorded in ``scan_results``.
    gate_evaluations:
        Optional list of per‑symbol gate evaluation dicts:
        ``{"symbol": ..., "gate_name": ..., "gate_type": ..., "passed": bool,
        "value": ..., "threshold": ..., "message": ...}``.
    strategy_version:
        Strategy version string.
    config_snapshot:
        Optional JSON-serialised configuration snapshot.

    Returns
    -------
    dict
        ``{
            "session_date": date.isoformat(),
            "run_id": str,
            "status": "running",
            "recorded_scan_rows": int,
        }``
    """
    run_repo = TradingRunRepository(get_db())
    scan_repo = ScanResultRepository(get_db())
    sig_repo = SignalEvaluationRepository(get_db())
    observation_repo = DetectorObservationRepository(get_db())

    run_id = run_repo.start(
        run_date=session_date,
        run_type="scan",
        strategy_version=strategy_version or "1.0.0",
        config_snapshot=config_snapshot,
    )

    recorded_scan_rows = 0
    if scan_result is not None:
        details = getattr(scan_result, "analysis_details", [])
        if details:
            for analysis in details:
                plan = analysis.get("trade_plan") or {}
                scan_id = scan_repo.record(
                    run_id=run_id,
                    symbol=analysis["symbol"],
                    scan_date=session_date,
                    decision=analysis.get("decision", "NO_TRADE"),
                    pattern=analysis.get("pattern"),
                    direction=plan.get("direction"),
                    entry=plan.get("entry"),
                    stop=plan.get("stop"),
                    target=plan.get("target"),
                    rr=plan.get("rr"),
                )
                serialized_observation = analysis.get("pattern_observation")
                if serialized_observation:
                    observation_repo.save(
                        PatternSchema.model_validate(serialized_observation),
                        run_id=run_id,
                        scan_id=scan_id,
                    )
                for gate in analysis.get("gate_results", []):
                    sig_repo.record(
                        run_id=run_id,
                        symbol=analysis["symbol"],
                        gate_name=gate.get("gate", ""),
                        gate_type=gate.get("gate_type", ""),
                        passed=bool(gate.get("passed", False)),
                        value=str(gate.get("value")) if gate.get("value") is not None else None,
                        threshold=str(gate.get("threshold")) if gate.get("threshold") is not None else None,
                        message=gate.get("message"),
                        evidence_ids=gate.get("evidence_ids", ()),
                    )
                recorded_scan_rows += 1
        else:
            for symbol_plan in getattr(scan_result, "qualified", []):
                scan_repo.record(
                    run_id=run_id,
                    symbol=symbol_plan.symbol,
                    scan_date=session_date,
                    decision="TRADE",
                    pattern=symbol_plan.pattern,
                    direction=str(symbol_plan.direction),
                    entry=symbol_plan.entry,
                    stop=symbol_plan.stop,
                    target=symbol_plan.target,
                    rr=symbol_plan.rr,
                )
                recorded_scan_rows += 1
            for symbol_plan in getattr(scan_result, "no_pattern", []):
                scan_repo.record(
                    run_id=run_id,
                    symbol=symbol_plan,
                    scan_date=session_date,
                    decision="NO_TRADE",
                    pattern=None,
                    direction=None,
                    entry=None,
                    stop=None,
                    target=None,
                    rr=None,
                )
                recorded_scan_rows += 1

    if gate_evaluations:
        for eval_item in gate_evaluations:
            sig_repo.record(
                run_id=run_id,
                symbol=eval_item.get("symbol", ""),
                gate_name=eval_item.get("gate_name", ""),
                gate_type=eval_item.get("gate_type", ""),
                passed=bool(eval_item.get("passed", False)),
                value=str(eval_item.get("value")) if eval_item.get("value") is not None else None,
                threshold=str(eval_item.get("threshold")) if eval_item.get("threshold") is not None else None,
                message=eval_item.get("message"),
                evidence_ids=eval_item.get("evidence_ids", ()),
            )

    return {
        "session_date": session_date.isoformat(),
        "run_id": run_id,
        "status": "running",
        "recorded_scan_rows": recorded_scan_rows,
    }
