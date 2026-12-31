"""Causal, deterministic preparation of OHLCV bars for detector calls."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import math

import pandas as pd


@dataclass(frozen=True)
class AsOfBars:
    """Prepared bars plus explicit input limitations."""

    bars: pd.DataFrame
    as_of: date
    excluded_future_bars: int = 0
    reason_codes: tuple[str, ...] = ()


def prepare_as_of_bars(bars: pd.DataFrame, as_of: date | str) -> AsOfBars:
    """Sort and validate unique session bars, excluding anything after ``as_of``.

    Duplicate session keys are rejected because choosing one would hide a data
    conflict. Rows after the decision date are explicitly counted and cannot
    influence the returned frame.
    """
    decision_date = pd.Timestamp(as_of).date()
    if bars is None:
        bars = pd.DataFrame()
    frame = bars.copy()
    if frame.empty:
        return AsOfBars(frame, decision_date, 0, ("INSUFFICIENT_HISTORY",))
    try:
        index = pd.to_datetime(frame.index, errors="raise").date
    except (TypeError, ValueError) as exc:
        raise ValueError("bar index must contain valid session dates") from exc
    frame.index = pd.Index(index, name=frame.index.name or "date")
    if frame.index.has_duplicates:
        raise ValueError("duplicate bar session dates are invalid")
    frame = frame.sort_index(kind="stable")
    future_mask = frame.index > decision_date
    future_count = int(future_mask.sum())
    frame = frame.loc[~future_mask]
    reasons = ("POST_AS_OF_BARS_EXCLUDED",) if future_count else ()
    if frame.empty:
        reasons += ("INSUFFICIENT_HISTORY",)
    else:
        required = ("open", "high", "low", "close")
        missing = [column for column in required if column not in frame.columns]
        if missing:
            raise ValueError(f"missing required OHLC fields: {', '.join(missing)}")
        for session, row in frame.iterrows():
            try:
                open_price, high, low, close = (float(row[name]) for name in required)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid OHLC values at {session}") from exc
            if not all(math.isfinite(value) for value in (open_price, high, low, close)):
                raise ValueError(f"non-finite OHLC values at {session}")
            if high < low or not (low <= open_price <= high) or not (low <= close <= high):
                raise ValueError(f"OHLC bounds are invalid at {session}")
    return AsOfBars(frame, decision_date, future_count, reasons)
