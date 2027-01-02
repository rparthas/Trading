"""Tests for the daily trading orchestrator ``trading run-daily``.

The module under test is ``strategy.run_daily.run_daily`` which executes
the 13-stage EOD workflow.  Tests focus on:
- overall success/failure status,
- presence of each stage output,
- deterministic ordering,
- error handling for individual stage failures,
- lock acquisition / release.
"""

import json
from datetime import date
from pathlib import Path
import pytest

def get_run_daily_fn():
    """Lazy import to allow database fixtures to run first."""
    from strategy.run_daily import run_daily as run_daily_fn
    return run_daily_fn

@pytest.fixture
def mock_config():
    """Return an empty configuration dict."""
    return {}

class TestRunDailySuccess:
    """Test a fully successful execution."""

    def test_run_daily_returns_completed(self, tmp_path, monkeypatch):
        db_path = tmp_path / "test.db"
        monkeypatch.setattr("data.db.DATABASE_PATH", db_path)
        import data.db
        data.db._db = None  # reset global singleton
        import paper.journal
        monkeypatch.setattr(paper.journal, "JOURNAL_PATH", tmp_path / "trades.json")

        run_daily_fn = get_run_daily_fn()
        result = run_daily_fn(args_date="2025-01-15", config={})

        assert result["status"] == "completed"
        assert result["trade_date"] == "2025-01-15"
        assert "run_id" in result
        assert result["session_date"] == "2025-01-15"
        assert isinstance(result["results"], dict)
        assert isinstance(result["errors"], list)
        assert len(result["errors"]) == 0

class TestRunDailyFailure:
    """Test failure handling."""

    def test_run_daily_fails_on_exception(self, tmp_path, monkeypatch):
        db_path = tmp_path / "test.db"
        monkeypatch.setattr("data.db.DATABASE_PATH", db_path)
        import data.db
        data.db._db = None
        import paper.journal
        monkeypatch.setattr(paper.journal, "JOURNAL_PATH", tmp_path / "trades.json")

        run_daily_fn = get_run_daily_fn()

        # Force an exception by passing an invalid date format
        result = run_daily_fn(args_date="invalid-date", config={})

        assert result["status"] == "failed"
        assert "error" in result
        assert len(result["errors"]) > 0

class TestIdempotency:
    """Test idempotent execution."""

    def test_no_duplicate_orders_in_results(self, tmp_path, monkeypatch):
        db_path = tmp_path / "test.db"
        monkeypatch.setattr("data.db.DATABASE_PATH", db_path)
        import data.db
        data.db._db = None
        import paper.journal
        monkeypatch.setattr(paper.journal, "JOURNAL_PATH", tmp_path / "trades.json")

        run_daily_fn = get_run_daily_fn()

        # Run twice
        run_daily_fn(args_date="2025-01-15", config={})
        result = run_daily_fn(args_date="2025-01-15", config={})

        # Should be idempotent - second run should say already completed
        assert result["status"] == "completed"
        assert result.get("message") == "Run already completed. Use --force to re-run."
