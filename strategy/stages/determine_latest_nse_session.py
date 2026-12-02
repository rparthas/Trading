"""Stage 1 — Determine latest completed NSE session.

This stage identifies the most recent completed trading session date
on which the workflow should operate.  The result is deterministic:
given a reference date, it returns the latest weekday (Mon–Fri) that
is on or before the reference date, skipping weekends.  If a list of
already‑completed run dates is supplied it prefers the most recent
completed session that is not after the reference date.
"""

from datetime import date, timedelta


def _is_weekend(d: date) -> bool:
    return d.weekday() >= 5  # Saturday=5, Sunday=6


def determine_latest_nse_session(
    as_of: date | None = None,
    *,
    completed_run_dates: list[date] | None = None,
) -> date:
    """Return the latest completed NSE session on or before *as_of*.

    Parameters
    ----------
    as_of:
        Reference date (defaults to ``date.today()``).
    completed_run_dates:
        Optional list of dates from previously completed runs.
        If provided, the most recent completed date not after *as_of*
        is returned; this enables idempotent resuming.

    Returns
    -------
    date
        The latest completed NSE session date.
    """
    target = as_of or date.today()

    # If the caller supplied completed run dates, prefer the most recent
    # one that does not exceed the target date.
    if completed_run_dates:
        valid = [d for d in completed_run_dates if d <= target]
        if valid:
            return max(valid)

    # Fallback: walk backwards from *target* skipping weekends.
    candidate = target
    while _is_weekend(candidate):
        candidate -= timedelta(days=1)
    # Ensure we do not return the target itself if it happens to be a
    # weekend that the loop already skipped (the while handles it).
    return candidate