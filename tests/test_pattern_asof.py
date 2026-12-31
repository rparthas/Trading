from datetime import date

import pandas as pd
import pytest

from patterns.asof import prepare_as_of_bars
from patterns.api import detect_as_of
from config import load_strategy


def test_prepare_as_of_sorts_and_excludes_future_rows_explicitly():
    bars = pd.DataFrame(
        {"open": [3.0, 1.0, 2.0], "high": [4.0, 2.0, 3.0], "low": [2.0, 0.0, 1.0],
         "close": [3.0, 1.0, 2.0]},
        index=pd.to_datetime(["2026-01-03", "2026-01-01", "2026-01-02"]),
    )
    prepared = prepare_as_of_bars(bars, date(2026, 1, 2))
    assert list(prepared.bars["close"]) == [1.0, 2.0]
    assert prepared.excluded_future_bars == 1
    assert prepared.reason_codes == ("POST_AS_OF_BARS_EXCLUDED",)


def test_prepare_as_of_does_not_use_future_only_input():
    bars = pd.DataFrame({"open": [3.0], "high": [4.0], "low": [2.0], "close": [3.0]},
                        index=pd.to_datetime(["2026-01-03"]))
    prepared = prepare_as_of_bars(bars, date(2026, 1, 2))
    assert prepared.bars.empty
    assert prepared.reason_codes == ("POST_AS_OF_BARS_EXCLUDED", "INSUFFICIENT_HISTORY")


def test_prepare_as_of_rejects_duplicate_sessions():
    bars = pd.DataFrame({"open": [1.0, 2.0], "high": [2.0, 3.0], "low": [0.0, 1.0], "close": [1.0, 2.0]},
                        index=pd.to_datetime(["2026-01-01"] * 2))
    with pytest.raises(ValueError, match="duplicate"):
        prepare_as_of_bars(bars, date(2026, 1, 2))


def test_prepare_as_of_rejects_invalid_visible_ohlc_but_ignores_future_invalid_bar():
    dates = pd.to_datetime(["2026-01-01", "2026-01-03"])
    bars = pd.DataFrame(
        {"open": [1.0, 100.0], "high": [2.0, 0.0], "low": [0.0, 100.0],
         "close": [1.0, 100.0]}, index=dates,
    )
    assert len(prepare_as_of_bars(bars, date(2026, 1, 2)).bars) == 1
    bars.index = pd.to_datetime(["2026-01-01", "2026-01-02"])
    with pytest.raises(ValueError, match="OHLC bounds"):
        prepare_as_of_bars(bars, date(2026, 1, 2))


def test_as_of_detector_ignores_later_bar_changes():
    index = pd.bdate_range(end="2026-01-05", periods=21)
    values = [100 - i for i in range(20)] + [80]
    base = pd.DataFrame(
        {"open": values, "high": [v + 0.4 for v in values], "low": [v - 0.5 for v in values],
         "close": values, "volume": [1000] * len(values)}, index=index,
    )
    as_of = index[-2].date()
    changed = base.copy()
    changed.iloc[-1] = [1.0, 1000.0, 0.1, 999.0, 1e12]
    first, first_input = detect_as_of(base, as_of=as_of, config=load_strategy())
    second, second_input = detect_as_of(changed, as_of=as_of, config=load_strategy())
    assert first == second
    assert first_input.excluded_future_bars == second_input.excluded_future_bars == 1
