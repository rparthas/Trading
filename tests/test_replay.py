"""Tests for portfolio replay and reconciliation."""

from datetime import date
from data.replay import PortfolioReplay, ReplayResult


class TestPortfolioReplay:
    def test_replay_trades(self):
        replay = PortfolioReplay()
        result = replay.replay(
            trades=[{"pnl": 100.0}, {"pnl": 50.0}],
            starting_equity=1000.0,
            replay_date=date(2026, 12, 2),
        )
        assert result.trades_replayed == 2
        assert result.ending_equity == 1150.0
        assert result.reconciled is True

    def test_reconcile_with_actual(self):
        replay = PortfolioReplay()
        result = replay.replay(
            trades=[{"pnl": 100.0}],
            starting_equity=1000.0,
            replay_date=date(2026, 12, 2),
        )
        reconciled = replay.reconcile_with_actual(result, 1100.0, [])
        assert reconciled.reconciled is True
        assert reconciled.ending_equity == 1100.0

        # Mismatch case
        reconciled2 = replay.reconcile_with_actual(result, 1200.0, [])
        assert reconciled2.reconciled is False
        assert len(reconciled2.discrepancies) > 0
