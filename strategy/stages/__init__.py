"""Daily trading orchestrator — explicit execution stages.

Each stage in this package implements one step of the daily EOD workflow:

1. determine_latest_nse_session
2. fetch_missing_market_data
3. validate_universe
4. evaluate_pending_orders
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

from strategy.stages.apply_risk_constraints import apply_risk_constraints
from strategy.stages.calculate_equity import calculate_portfolio_equity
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
from strategy.stages.determine_latest_nse_session import determine_latest_nse_session

__all__ = [
    "apply_risk_constraints",
    "calculate_portfolio_equity",
    "determine_latest_nse_session",
    "evaluate_new_positions",
    "evaluate_pending_orders",
    "fetch_missing_market_data",
    "generate_candidates",
    "generate_daily_report",
    "generate_paper_orders",
    "persist_decisions",
    "refresh_positions",
    "run_nifty100_scan",
    "validate_universe",
]


def __getattr__(name: str):
    stage_map = {
        "determine_latest_nse_session": determine_latest_nse_session,
        "fetch_missing_market_data": fetch_missing_market_data,
        "validate_universe": validate_universe,
        "evaluate_pending_orders": evaluate_pending_orders,
        "refresh_positions": refresh_positions,
        "evaluate_new_positions": evaluate_new_positions,
        "run_nifty100_scan": run_nifty100_scan,
        "generate_candidates": generate_candidates,
        "apply_risk_constraints": apply_risk_constraints,
        "generate_paper_orders": generate_paper_orders,
        "persist_decisions": persist_decisions,
        "calculate_equity": calculate_portfolio_equity,
        "generate_daily_report": generate_daily_report,
    }
    if name in stage_map:
        return stage_map[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
