"""Stable detector entry points with an explicit decision-time boundary."""

from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd

from models.trade import PatternResult
from patterns.asof import AsOfBars, prepare_as_of_bars
from patterns.detect import detect_best_pattern


def detect_as_of(
    bars: pd.DataFrame,
    *,
    as_of: date | str,
    config: dict[str, Any],
) -> tuple[PatternResult | None, AsOfBars]:
    """Run the compatibility detector on bars visible at a completed EOD date.

    Future rows are excluded and reported by the returned ``AsOfBars`` record;
    duplicate sessions or malformed date indexes fail with a controlled error.
    """
    prepared = prepare_as_of_bars(bars, as_of)
    if prepared.bars.empty:
        return None, prepared
    return detect_best_pattern(prepared.bars, config), prepared
