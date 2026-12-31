"""Stage 8 — Generate long/short candidates.

Converts the qualified ``TradePlan`` objects produced by the NIFTY 100
scan into plain candidate records ready for risk filtering and order
generation.
"""

from typing import Any


def generate_candidates(
    scan_result: object,
) -> dict[str, Any]:
    """Generate long/short candidate records from a scan result.

    Parameters
    ----------
    scan_result:
        A ``ScanResult`` object (or any object exposing a ``qualified``
        list of ``TradePlan`` objects) returned by ``run_nifty100_scan``.

    Returns
    -------
    dict
        ``{
            "candidates": list[dict],
            "long_candidates": list[dict],
            "short_candidates": list[dict],
            "count": int,
        }``
    """
    qualified = getattr(scan_result, "qualified", [])
    candidates: list[dict[str, Any]] = []

    for plan in qualified:
        candidates.append(
            {
                "symbol": plan.symbol,
                "direction": plan.direction.value if hasattr(plan.direction, "value") else str(plan.direction),
                "pattern": plan.pattern,
                "pattern_observation_id": getattr(plan, "pattern_observation_id", None),
                "prior_trend": plan.prior_trend,
                "entry": float(plan.entry),
                "stop": float(plan.stop),
                "target": float(plan.target),
                "rr": float(plan.rr),
                "shares": int(plan.shares),
                "volume_ratio": float(plan.volume_ratio),
                "support": plan.support,
                "resistance": plan.resistance,
                "macd": plan.macd,
                "rsi": plan.rsi,
                "holding_period_days": plan.holding_period_days,
                "scan_date": str(plan.scan_date) if plan.scan_date else None,
            }
        )

    long_candidates = [c for c in candidates if c["direction"] == "LONG"]
    short_candidates = [c for c in candidates if c["direction"] == "SHORT"]

    return {
        "candidates": candidates,
        "long_candidates": long_candidates,
        "short_candidates": short_candidates,
        "count": len(candidates),
    }
