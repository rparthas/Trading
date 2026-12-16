"""Stage 3 — Validate universe completeness / data quality.

This stage checks that every symbol in the configured universe has
sufficient market data for the target session and that the data meets
basic quality requirements (non‑empty, required columns present, no
excessive NaNs).  The result enables downstream stages to skip or
flag symbols that cannot be traded.
"""

from datetime import date
from typing import Any

import pandas as pd

from config import load_strategy, load_universe
from data.loader import get_loader


def validate_universe(
    session_date: date,
    *,
    symbols: list[str] | None = None,
    cfg: dict | None = None,
    loader=None,
) -> dict[str, Any]:
    """Validate that the universe has adequate data for the session.

    Parameters
    ----------
    session_date:
        The trading session being validated.
    symbols:
        Optional symbol list.  If omitted the universe from config is
        used.
    cfg:
        Optional configuration dict.  If omitted, the global config is
        loaded.

    Returns
    -------
    dict
        ``{
            "session_date": session_date,
            "valid": bool,                       # True iff every symbol passed
            "valid_symbols": list[str],         # symbols that have adequate data
            "missing_symbols": list[str],       # symbols with insufficient data
            "data_quality_issues": list[tuple[str, str]]  # (symbol, issue)
        }``
    """
    cfg = cfg or load_strategy()
    symbols = symbols or load_universe()

    loader = loader or get_loader()
    lookback_cfg = cfg.get("timeframe", {}).get("lookback_months", 12)
    # Use a short lookback to just check availability
    start = _session_start(session_date, lookback_cfg)

    valid_symbols: list[str] = []
    missing_symbols: list[str] = []
    data_quality_issues: list[tuple[str, str]] = []
    loaded_frames: dict[str, pd.DataFrame] = {}

    for sym in symbols:
        try:
            df = loader.load_ohlcv(sym, start, session_date)
            if df is None or df.empty:
                missing_symbols.append(sym)
                data_quality_issues.append((sym, "no data available"))
                continue
            loaded_frames[sym] = df
            # Basic quality: non‑empty, required OHLCV columns, no all‑NaN closes
            required = {"open", "high", "low", "close", "volume"}
            if not required.issubset(set(df.columns)):
                missing_symbols.append(sym)
                data_quality_issues.append(
                    (sym, f"missing required columns {required - set(df.columns)}")
                )
                continue
            # Check that close series has at least one non‑NaN value
            if df["close"].isna().all():
                missing_symbols.append(sym)
                data_quality_issues.append((sym, "all‑NaN close series"))
                continue
            if not df.index.is_monotonic_increasing or df.index.has_duplicates:
                missing_symbols.append(sym)
                data_quality_issues.append((sym, "malformed bars: unsorted or duplicate dates"))
                continue
            if any(df[col].isna().any() for col in required):
                missing_symbols.append(sym)
                data_quality_issues.append((sym, "malformed bars: missing OHLCV values"))
                continue
            if ((df["high"] < df["low"]).any() or (df["close"] <= 0).any()
                    or (df["open"] <= 0).any() or (df["high"] <= 0).any()
                    or (df["low"] <= 0).any() or (df["volume"] < 0).any()
                    or (df["close"] > df["high"]).any() or (df["close"] < df["low"]).any()):
                missing_symbols.append(sym)
                data_quality_issues.append((sym, "malformed bars: invalid OHLCV values"))
                continue
            last_bar = pd.Timestamp(df.index[-1]).date()
            if (session_date - last_bar).days > int(cfg.get("data", {}).get("max_stale_days", 5)):
                missing_symbols.append(sym)
                data_quality_issues.append((sym, f"stale data: last bar {last_bar}"))
                continue
            # Check for extreme volume zeros that may indicate bad data
            if (df["volume"] == 0).all():
                missing_symbols.append(sym)
                data_quality_issues.append((sym, "all‑zero volume"))
                continue
            valid_symbols.append(sym)
        except Exception as exc:  # noqa: BLE001
            missing_symbols.append(sym)
            data_quality_issues.append((sym, f"load error: {exc}"))

    # Infer exchange sessions from dates observed for most symbols. A union
    # makes a single stray bar look like a required session for the entire
    # universe; use a majority quorum so isolated bad dates cannot invalidate
    # every otherwise healthy symbol. With tiny test/custom universes, require
    # at least two symbols (or all symbols when there is only one).
    date_counts: dict[date, int] = {}
    for sym in valid_symbols:
        for observed_date in set(pd.DatetimeIndex(loaded_frames[sym].index).date):
            if observed_date <= session_date:
                date_counts[observed_date] = date_counts.get(observed_date, 0) + 1
    quorum = max(1, (len(valid_symbols) + 1) // 2)
    session_dates = {d for d, count in date_counts.items() if count >= quorum}
    for sym in list(valid_symbols):
        observed = set(pd.DatetimeIndex(loaded_frames[sym].index).date)
        missing_sessions = sorted(d for d in session_dates if d not in observed)
        if missing_sessions:
            valid_symbols.remove(sym)
            missing_symbols.append(sym)
            data_quality_issues.append((sym, f"missing session bars: {', '.join(d.isoformat() for d in missing_sessions[:5])}"))

    if data_quality_issues:
        from data.db import AuditEventRepository, get_db
        audit = AuditEventRepository(get_db())
        for symbol, reason in data_quality_issues:
            audit.record(event_type="market_data_quality", entity_type="symbol",
                         entity_id=symbol, details=f"{session_date.isoformat()}: {reason}")

    return {
        "session_date": session_date,
        "valid": len(missing_symbols) == 0,
        "valid_symbols": valid_symbols,
        "missing_symbols": missing_symbols,
        "data_quality_issues": data_quality_issues,
    }


def _session_start(session_date: date, lookback_months: int) -> date:
    """Return a start date that guarantees at least one bar before session_date."""
    import pandas as pd
    return (pd.Timestamp(session_date) - pd.DateOffset(months=lookback_months)).date()
