"""Tests for evaluate_new_positions with multiple same-session exits."""

from datetime import date

import pandas as pd
import pytest

from paper.positions import close_paper_entry
from strategy.stages.evaluate_new_positions import evaluate_new_positions


def _make_entry(symbol: str, entry_date: date) -> dict:
    return {
        "id": f"id-{symbol}",
        "type": "paper",
        "status": "open",
        "symbol": symbol,
        "trade_date": entry_date.isoformat(),
        "direction": "LONG",
        "entry": 100.0,
        "stop": 90.0,
        "target": 120.0,
        "shares": 1,
        "pattern": "test",
        "prior_trend": "downtrend",
        "rr": 2.0,
        "scan_date": entry_date.isoformat(),
        "max_holding_days": 10,
        "created_at": "2024-01-01T00:00:00",
    }


def _df_with_bar(symbol: str, bar_date: date) -> pd.DataFrame:
    index = pd.DatetimeIndex([pd.Timestamp(bar_date)])
    return pd.DataFrame(
        {
            "open": [100.0],
            "high": [105.0],
            "low": [89.0],  # below stop 90 -> exit at stop
            "close": [100.0],
            "volume": [1000],
        },
        index=index,
    )


class StubLoader:
    def load_ohlcv(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        return _df_with_bar(symbol, date(2024, 1, 3))


@pytest.fixture(autouse=True)
def isolated_journal(tmp_path, monkeypatch):
    import paper.journal
    path = tmp_path / "trades.json"
    monkeypatch.setattr("paper.journal.JOURNAL_PATH", path)
    import data.db
    monkeypatch.setattr("data.db.DATABASE_PATH", tmp_path / "journal.db")
    data.db._db = None
    # Pre-populate journal with two open positions
    entries = [
        _make_entry("RELIANCE", date(2024, 1, 3)),
        _make_entry("TCS", date(2024, 1, 3)),
    ]
    # Both should exit at stop 90 (low 89) on 2024-01-03
    from paper.journal import save_journal
    save_journal(entries)


def test_multiple_same_session_exits_all_persisted():
    session_date = date(2024, 1, 3)
    result = evaluate_new_positions(session_date, loader=StubLoader())
    assert len(result["exited"]) == 2
    # Reload journal from disk
    from paper.journal import load_journal
    journal = load_journal()
    closed = [e for e in journal if e["status"] == "closed"]
    assert len(closed) == 2, f"Expected 2 closed entries, got {len(closed)}"
    for e in closed:
        assert e["exit_reason"] == "stop"
    assert sum(e["pnl"] for e in closed) == -20.0
    assert 500000 + sum(e["pnl"] for e in closed) == 499980


@pytest.mark.parametrize("trade_date", [
    "2024-01-03",
    "2024-01-03T09:01:12.265502",
    "2024-01-03T09:01:12+05:30",
])
def test_same_session_idempotency_accepts_date_and_datetime_strings(trade_date):
    from paper.journal import save_journal

    entry = _make_entry("DATEFMT", date(2024, 1, 3))
    entry["trade_date"] = trade_date
    save_journal([entry])

    result = evaluate_new_positions(date(2024, 1, 3), loader=StubLoader())

    assert result["evaluated"] == 1
    assert result["exited"][0]["symbol"] == "DATEFMT"
