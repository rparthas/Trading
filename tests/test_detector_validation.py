from dataclasses import replace
from datetime import date

from strategy.detector_validation import (
    PREREGISTERED_STRUCTURE_STUDY,
    evaluate_preregistered_study,
)


def test_preregistered_windows_are_chronological_and_costs_are_frozen():
    plan = PREREGISTERED_STRUCTURE_STUDY
    plan.validate()
    assert plan.development_end < plan.validation_start < plan.validation_end < plan.oos_start
    assert plan.transaction_cost_pct_per_side == 0.05
    assert plan.slippage_pct_per_side == 0.05


def test_missing_trades_report_insufficient_sample_and_survivorship_limit():
    report = evaluate_preregistered_study([])
    assert report["status"] == "insufficient_sample"
    assert report["directions"]["LONG"]["gate"] == "insufficient_sample"
    assert report["promotion"].startswith("explicit_owner_approval_required")
    assert "survivorship-biased" in report["survivorship_limitation"]
    assert report["forward_paper_gate"] == "not_started"


def test_direction_gates_use_costs_bootstrap_and_forward_review_only():
    trades = []
    for index in range(200):
        direction = "LONG" if index % 2 == 0 else "SHORT"
        trades.append({
            "direction": direction,
            "signal_date": date(2024, 1, 2),
            "pnl": 500.0,
            "entry_price": 100.0,
            "exit_price": 101.0,
            "shares": 1,
            "regime": "range" if index % 3 else "trend",
        })
    plan = replace(PREREGISTERED_STRUCTURE_STUDY, bootstrap_replicates=100)
    report = evaluate_preregistered_study(
        trades, plan=plan, forward_paper_sessions=90,
        baseline_results={"directions": {"LONG": {"net_expectancy": 400.0}, "SHORT": {"net_expectancy": 450.0}}},
        leakage_checks={"as_of_bar_cutoff": True, "pivot_confirmation_delay": True,
                        "future_bar_invariance": True, "next_session_entry": True},
    )
    assert report["status"] == "completed"
    assert report["windows"]["untouched_oos"]["closed_trade_count"] == 200
    for direction in ("LONG", "SHORT"):
        result = report["directions"][direction]
        assert result["closed_trade_count"] == 100
        assert result["gate"] == "research_gate_passed_pending_forward_paper"
        assert result["candidate_vs_baseline_expectancy_delta"] > 0
    assert report["leakage_checks"]["status"] == "passed"
    assert report["provisional_gate"] == "pass"
    assert report["forward_paper_gate"] == "eligible_for_owner_review"


def test_forward_paper_failures_block_owner_review_eligibility():
    report = evaluate_preregistered_study([], forward_paper_sessions=90, forward_paper_unresolved_failures=1)
    assert report["forward_paper_gate"] == "failed_unresolved_data_accounting_or_idempotency_issues"
