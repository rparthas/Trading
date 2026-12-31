"""Preregistered, cost-aware validation for experimental detector candidates.

This module reports research gates. It has no promotion or strategy mutation
path and treats absent evaluation data as an insufficient sample.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import date
from typing import Any, Iterable


@dataclass(frozen=True)
class DetectorStudyPlan:
    study_id: str
    hypothesis: str
    detector_version: str
    parameters: tuple[tuple[str, str], ...]
    development_start: date
    development_end: date
    validation_start: date
    validation_end: date
    oos_start: date
    oos_end: date
    entry_rule: str
    transaction_cost_pct_per_side: float
    slippage_pct_per_side: float
    baseline: str
    universe: str
    survivorship_limitation: str
    bootstrap_replicates: int = 2000
    bootstrap_block_size: int = 5
    seed: int = 34044

    def validate(self) -> None:
        windows = (
            (self.development_start, self.development_end),
            (self.validation_start, self.validation_end),
            (self.oos_start, self.oos_end),
        )
        if any(start > end for start, end in windows):
            raise ValueError("study windows must have start <= end")
        if not (self.development_end < self.validation_start < self.validation_end < self.oos_start):
            raise ValueError("development, validation, and OOS windows must be chronological and non-overlapping")
        if self.transaction_cost_pct_per_side < 0 or self.slippage_pct_per_side < 0:
            raise ValueError("cost and slippage assumptions cannot be negative")
        if self.bootstrap_replicates < 100 or self.bootstrap_block_size < 1:
            raise ValueError("bootstrap needs at least 100 replicates and a positive block size")


PREREGISTERED_STRUCTURE_STUDY = DetectorStudyPlan(
    study_id="PD-11-structure-observation-v1",
    hypothesis=(
        "For research only, a separately specified candidate policy using causal confirmed structure observations "
        "may improve after-cost expectancy versus the unchanged legacy candle baseline."
    ),
    detector_version="structure-2x2-v1+lifecycles-v1",
    parameters=(
        ("pivot", "2-left/2-right, unique extrema only; ties/outside bars ambiguous"),
        ("bos", "wick candidate level; completed close beyond level required"),
        ("zone_tolerance", "0.5 x ATR(14), as-of available"),
        ("false_break", "outside close followed by inside close within two sessions"),
        ("qualification", "experimental detectors disabled by default; candidate policy must be separately versioned"),
    ),
    development_start=date(2014, 1, 1),
    development_end=date(2020, 12, 31),
    validation_start=date(2021, 1, 1),
    validation_end=date(2022, 12, 31),
    oos_start=date(2023, 1, 1),
    oos_end=date(2026, 12, 31),
    entry_rule="completed EOD signal; next eligible session open; existing adverse-first daily OHLC ambiguity policy",
    transaction_cost_pct_per_side=0.05,
    slippage_pct_per_side=0.05,
    baseline="unchanged legacy candle detector and current strategy version",
    universe="NIFTY 100 current available constituent series",
    survivorship_limitation=(
        "Point-in-time membership is unavailable; label every result current-constituent/survivorship-biased and make no unbiased NIFTY 100 claim."
    ),
)
PREREGISTERED_STRUCTURE_STUDY.validate()


def _value(trade: Any, key: str, default: Any = None) -> Any:
    if isinstance(trade, dict):
        return trade.get(key, default)
    return getattr(trade, key, default)


def _date_value(trade: Any) -> date | None:
    raw = _value(trade, "signal_date", _value(trade, "scan_date"))
    if raw is None:
        return None
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _window_records(trades: Iterable[Any], start: date, end: date) -> tuple[list[Any], int]:
    selected: list[tuple[date, Any]] = []
    excluded = 0
    for trade in trades:
        signal_date = _date_value(trade)
        if signal_date is None or signal_date < start or signal_date > end:
            excluded += 1
            continue
        selected.append((signal_date, trade))
    selected.sort(key=lambda pair: (pair[0], str(_value(pair[1], "symbol", ""))))
    return [trade for _, trade in selected], excluded


def _moving_block_ci(values: list[float], *, replicates: int, block_size: int, seed: int) -> tuple[float, float] | None:
    if not values:
        return None
    rng = random.Random(seed)
    n = len(values)
    size = min(block_size, n)
    block_count = math.ceil(n / size)
    means: list[float] = []
    for _ in range(replicates):
        sample: list[float] = []
        for _ in range(block_count):
            start = rng.randrange(n)
            sample.extend(values[(start + offset) % n] for offset in range(size))
        means.append(sum(sample[:n]) / n)
    means.sort()
    lo = means[max(0, int(0.025 * (replicates - 1)))]
    hi = means[min(replicates - 1, int(0.975 * (replicates - 1)))]
    return lo, hi


def _net_pnl(trade: Any, plan: DetectorStudyPlan, cost_multiplier: float = 1.0) -> float | None:
    gross = _value(trade, "pnl")
    entry = _value(trade, "entry_price")
    exit_price = _value(trade, "exit_price")
    shares = _value(trade, "shares")
    if any(item is None for item in (gross, entry, exit_price, shares)):
        return None
    numbers = [float(item) for item in (gross, entry, exit_price, shares)]
    if any(not math.isfinite(item) for item in numbers):
        return None
    gross_value, entry_value, exit_value, share_count = numbers
    cost_pct = (plan.transaction_cost_pct_per_side + plan.slippage_pct_per_side) * cost_multiplier
    modeled_cost = (entry_value + exit_value) * share_count * cost_pct / 100.0
    return gross_value - modeled_cost


def _direction_result(
    trades: list[Any], plan: DetectorStudyPlan, direction: str, baseline_expectancy: float | None = None
) -> dict[str, Any]:
    relevant = [trade for trade in trades if str(_value(trade, "direction", "")).upper() == direction]
    pnl = [_net_pnl(trade, plan) for trade in relevant]
    valid = [value for value in pnl if value is not None]
    stressed = [_net_pnl(trade, plan, 2.0) for trade in relevant]
    stressed_valid = [value for value in stressed if value is not None]
    expectancy = sum(valid) / len(valid) if valid else None
    interval = _moving_block_ci(
        valid,
        replicates=plan.bootstrap_replicates,
        block_size=plan.bootstrap_block_size,
        seed=plan.seed + (1 if direction == "LONG" else 2),
    )
    equity = [1_000_000.0]
    for value in valid:
        equity.append(equity[-1] + value)
    peak = equity[0]
    max_drawdown_pct = 0.0
    for amount in equity[1:]:
        peak = max(peak, amount)
        if peak > 0:
            max_drawdown_pct = max(max_drawdown_pct, (peak - amount) / peak * 100.0)
    sufficient = len(relevant) >= 100 and len(valid) == len(relevant)
    gate = "insufficient_sample" if not sufficient else "failed"
    if sufficient and interval is not None and interval[0] > 0 and max_drawdown_pct <= 20 and stressed_valid and sum(stressed_valid) > 0:
        gate = "research_gate_passed_pending_forward_paper"
    regimes: dict[str, Any] = {}
    for trade, value in zip(relevant, valid):
        regime = _value(trade, "regime")
        if regime is not None:
            regimes.setdefault(str(regime), []).append(value)
    regime_report = (
        {name: {"trade_count": len(values), "net_expectancy": sum(values) / len(values)} for name, values in sorted(regimes.items())}
        if regimes else {"status": "not_supplied"}
    )
    return {
        "direction": direction,
        "closed_trade_count": len(relevant),
        "valid_cost_inputs": len(valid),
        "net_expectancy": expectancy,
        "net_expectancy_95pct_moving_block_ci": interval,
        "max_drawdown_pct": max_drawdown_pct if valid else None,
        "two_times_cost_net_expectancy": sum(stressed_valid) / len(stressed_valid) if stressed_valid else None,
        "baseline_net_expectancy": baseline_expectancy,
        "candidate_vs_baseline_expectancy_delta": (
            expectancy - baseline_expectancy if expectancy is not None and baseline_expectancy is not None else None
        ),
        "regimes": regime_report,
        "gate": gate,
    }


def evaluate_preregistered_study(
    oos_trades: Iterable[Any],
    *,
    plan: DetectorStudyPlan = PREREGISTERED_STRUCTURE_STUDY,
    development_trades: Iterable[Any] | None = None,
    validation_trades: Iterable[Any] | None = None,
    baseline_results: dict[str, Any] | None = None,
    leakage_checks: dict[str, bool] | None = None,
    forward_paper_sessions: int = 0,
    forward_paper_unresolved_failures: int = 0,
) -> dict[str, Any]:
    """Build an auditable report from untouched OOS trades; never promotes."""
    plan.validate()
    raw_trades = list(oos_trades)
    trades, oos_excluded = _window_records(raw_trades, plan.oos_start, plan.oos_end)
    dev = _window_records(development_trades or (), plan.development_start, plan.development_end)
    validation = _window_records(validation_trades or (), plan.validation_start, plan.validation_end)
    baseline_directions = (baseline_results or {}).get("directions", {})
    direction_results = {
        direction: _direction_result(
            trades,
            plan,
            direction,
            baseline_directions.get(direction, {}).get("net_expectancy"),
        )
        for direction in ("LONG", "SHORT")
    }
    required_leakage_checks = {
        "as_of_bar_cutoff",
        "pivot_confirmation_delay",
        "future_bar_invariance",
        "next_session_entry",
    }
    leakage_status = "not_supplied"
    if leakage_checks is not None:
        leakage_status = "passed" if required_leakage_checks.issubset(leakage_checks) and all(
            leakage_checks[name] for name in required_leakage_checks
        ) else "failed"
    all_pass = (
        leakage_status == "passed"
        and all(item["gate"] == "research_gate_passed_pending_forward_paper" for item in direction_results.values())
    )
    if forward_paper_sessions < 90:
        forward_gate = "not_started"
    elif forward_paper_unresolved_failures:
        forward_gate = "failed_unresolved_data_accounting_or_idempotency_issues"
    else:
        forward_gate = "eligible_for_owner_review"
    sample_insufficient = any(item["closed_trade_count"] < 100 for item in direction_results.values())
    return {
        "study_id": plan.study_id,
        "status": "insufficient_sample" if sample_insufficient else "completed",
        "hypothesis": plan.hypothesis,
        "detector_version": plan.detector_version,
        "parameters": dict(plan.parameters),
        "windows": {
            "development": {
                "start": plan.development_start.isoformat(), "end": plan.development_end.isoformat(),
                "closed_trade_count": len(dev[0]), "excluded_out_of_window_or_undated": dev[1],
                "status": "supplied" if development_trades is not None else "not_supplied",
            },
            "validation": {
                "start": plan.validation_start.isoformat(), "end": plan.validation_end.isoformat(),
                "closed_trade_count": len(validation[0]), "excluded_out_of_window_or_undated": validation[1],
                "status": "supplied" if validation_trades is not None else "not_supplied",
            },
            "untouched_oos": {
                "start": plan.oos_start.isoformat(), "end": plan.oos_end.isoformat(),
                "closed_trade_count": len(trades), "excluded_out_of_window_or_undated": oos_excluded,
                "status": "supplied" if raw_trades else "not_supplied",
            },
        },
        "fills_and_costs": {
            "entry_rule": plan.entry_rule,
            "transaction_cost_pct_per_side": plan.transaction_cost_pct_per_side,
            "slippage_pct_per_side": plan.slippage_pct_per_side,
            "stress_cost_multiplier": 2.0,
            "pnl_basis": "gross before these modeled costs",
        },
        "baseline": baseline_results or {"status": "not_supplied"},
        "universe": plan.universe,
        "survivorship_limitation": plan.survivorship_limitation,
        "directions": direction_results,
        "leakage_checks": {
            "status": leakage_status,
            "required": sorted(required_leakage_checks),
            "results": leakage_checks or {},
        },
        "provisional_gate": "pass" if all_pass else "not_passed",
        "forward_paper_sessions": forward_paper_sessions,
        "forward_paper_unresolved_failures": forward_paper_unresolved_failures,
        "forward_paper_gate": forward_gate,
        "promotion": "explicit_owner_approval_required; no automatic promotion",
    }
