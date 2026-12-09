"""Stage 7 — Run NIFTY 100 strategy scan.

Delegates to the existing ``scan_universe`` utility which qualifies
every symbol in the NIFTY 100 universe and returns trade plans for the
candidates that pass all mandatory gates.
"""

from datetime import date

from config import load_strategy
from strategy.scanner import scan_universe


def run_nifty100_scan(
    session_date: date,
    *,
    cfg: dict | None = None,
    symbols: list[str] | None = None,
    loader=None,
    write_audit: bool = True,
) -> dict:
    """Run the strategy scan over the NIFTY 100 universe for *session_date*.

    Parameters
    ----------
    session_date:
        Scan date.
    cfg:
        Optional configuration dict.  If omitted the global config is
        loaded.

    Returns
    -------
    dict
        ``{
            "session_date": session_date,
            "scan_result": ScanResult,
            "candidates_count": int,
            "qualified_count": int,
            "rejected_count": int,
            "no_pattern_count": int,
        }``
    """
    cfg = cfg or load_strategy()
    result = scan_universe(
        session_date,
        cfg=cfg,
        symbols=symbols,
        loader=loader,
        write_audit=write_audit,
    )
    return {
        "session_date": session_date,
        "scan_result": result,
        "candidates_count": result.candidates,
        "qualified_count": len(result.qualified),
        "rejected_count": len(result.rejected),
        "no_pattern_count": len(result.no_pattern),
    }
