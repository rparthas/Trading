"""Tests for the daily run state model and persistence."""

import os
import pytest
from datetime import date
from decimal import Decimal

from data.db import get_db, Database
from data.run_state import DailyRunState, RunStateRepository, StageStatus, Stage


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    """Use an isolated database for each test."""
    db_path = tmp_path / "test_run_state.db"
    monkeypatch.setattr("data.db.DATABASE_PATH", db_path)
    # Reset the global database instance
    import data.db
    data.db._db = None

    # Delete any existing database file
    if os.path.exists(str(db_path)):
        os.remove(str(db_path))

    db = data.db.get_db()
    db.init_schema()
    yield db


class TestDailyRunStateModel:
    """Tests for the DailyRunState Pydantic model."""

    def test_create_run_state(self, isolated_db):
        """Test creating a DailyRunState with default values."""
        state = DailyRunState(
            run_id="test-run-1",
            trade_date=date(2026, 12, 2),
        )
        assert state.run_id == "test-run-1"
        assert state.trade_date == date(2026, 12, 2)
        assert state.stages == {}
        assert state.idempotency_key is None
        assert state.locked is False
        assert state.error_message is None
        assert state.created_at == date.today()
        assert state.updated_at == date.today()

    def test_set_get_stage_status(self, isolated_db):
        """Test setting and getting stage status."""
        state = DailyRunState(
            run_id="test-run-2",
            trade_date=date(2026, 12, 2),
        )

        # Initially all stages default to PENDING
        assert state.get_stage_status("scan") == StageStatus.PENDING

        # Set to completed
        state.mark_stage_completed("scan")
        assert state.get_stage_status("scan") == StageStatus.COMPLETED

        # Set to in-progress
        state.mark_stage_started("analyze")
        assert state.get_stage_status("analyze") == StageStatus.IN_PROGRESS

        # Set to failed
        state.mark_stage_failed("plan", "Reason for failure")
        assert state.get_stage_status("plan") == StageStatus.FAILED
        assert state.error_message == "Reason for failure"

    def test_stage_transitions(self, isolated_db):
        """Test valid stage transitions."""
        state = DailyRunState(
            run_id="test-run-3",
            trade_date=date(2026, 12, 2),
        )

        # PENDING -> IN_PROGRESS -> COMPLETED
        assert state.get_stage_status("scan") == StageStatus.PENDING
        state.mark_stage_started("scan")
        assert state.get_stage_status("scan") == StageStatus.IN_PROGRESS
        state.mark_stage_completed("scan")
        assert state.get_stage_status("scan") == StageStatus.COMPLETED

        # Can also go directly to FAILED
        state.mark_stage_failed("analyze", "Error")
        assert state.get_stage_status("analyze") == StageStatus.FAILED

    def test_is_any_stage_pending(self, isolated_db):
        """Test checking if any stage is pending."""
        state = DailyRunState(
            run_id="test-run-4",
            trade_date=date(2026, 12, 2),
            stages={"scan": StageStatus.COMPLETED},
        )
        assert state.is_any_stage_pending() is False

        state2 = DailyRunState(
            run_id="test-run-5",
            trade_date=date(2026, 12, 2),
            stages={"scan": StageStatus.PENDING},
        )
        assert state2.is_any_stage_pending() is True

    def test_is_stage_completed(self, isolated_db):
        """Test checking if a stage is completed."""
        state = DailyRunState(
            run_id="test-run-6",
            trade_date=date(2026, 12, 2),
        )
        assert state.is_stage_completed("scan") is False

        state.mark_stage_completed("scan")
        assert state.is_stage_completed("scan") is True

    def test_is_stage_failed(self, isolated_db):
        """Test checking if a stage has failed."""
        state = DailyRunState(
            run_id="test-run-7",
            trade_date=date(2026, 12, 2),
        )
        assert state.is_stage_failed("scan") is False

        state.mark_stage_failed("scan", "Error message")
        assert state.is_stage_failed("scan") is True

    def test_to_from_dict(self, isolated_db):
        """Test serialization/deserialization via dict."""
        original = DailyRunState(
            run_id="test-round-trip",
            trade_date=date(2026, 12, 2),
            stages={"scan": StageStatus.COMPLETED, "analyze": StageStatus.FAILED},
            idempotency_key="key-123",
            locked=True,
            error_message="Test error",
        )

        d = original.to_dict()
        recovered = DailyRunState.from_dict(d)

        assert recovered.run_id == original.run_id
        assert recovered.trade_date == original.trade_date
        assert recovered.stages == original.stages
        assert recovered.idempotency_key == original.idempotency_key
        assert recovered.locked == original.locked
        assert recovered.error_message == original.error_message

    def test_idempotency_key(self, isolated_db):
        """Test idempotency key functionality."""
        state = DailyRunState(
            run_id="test-idem",
            trade_date=date(2026, 12, 2),
            idempotency_key="unique-key-456",
        )
        assert state.idempotency_key == "unique-key-456"
        assert state.get_stage_status("scan") == StageStatus.PENDING

    def test_default_values(self, isolated_db):
        """Test default values on model creation."""
        state = DailyRunState(run_id="minimal")
        assert state.trade_date == date.today()
        assert state.stages == {}
        assert state.idempotency_key is None
        assert state.locked is False
        assert state.error_message is None


class TestRunStateRepository:
    """Tests for the RunStateRepository persistence layer."""

    def test_save_and_get_run_state(self, isolated_db):
        """Test saving and retrieving a run state."""
        repo = RunStateRepository(isolated_db)
        state = DailyRunState(
            run_id="repo-test-1",
            trade_date=date(2026, 12, 2),
        )
        repo.save(state)
        retrieved = repo.get("repo-test-1")
        assert retrieved is not None
        assert retrieved.run_id == "repo-test-1"
        assert retrieved.trade_date == date(2026, 12, 2)

    def test_get_by_trade_date(self, isolated_db):
        """Get all run states for a given trade date."""
        repo = RunStateRepository(isolated_db)

        # Create states for different dates
        state1 = DailyRunState(run_id="date-20261201", trade_date=date(2026, 12, 1))
        state2 = DailyRunState(run_id="date-20261202", trade_date=date(2026, 12, 2))
        state3 = DailyRunState(run_id="date-20261203", trade_date=date(2026, 12, 3))

        repo.save(state1)
        repo.save(state2)
        repo.save(state3)

        # Get states for 2026-12-02
        states = repo.get_by_trade_date(date(2026, 12, 2))
        assert len(states) == 1
        assert states[0].run_id == "date-20261202"

        # Get states for 2026-12-01
        states = repo.get_by_trade_date(date(2026, 12, 1))
        assert len(states) == 1
        assert states[0].run_id == "date-20261201"

    def test_list_failed_runs(self, isolated_db):
        """List failed runs."""
        repo = RunStateRepository(isolated_db)

        # Create a failed state
        state1 = DailyRunState(run_id="failed-1", trade_date=date(2026, 12, 1))
        state1.mark_stage_failed("scan", "Network error")
        repo.save(state1)

        # Create a completed state
        state2 = DailyRunState(run_id="completed-1", trade_date=date(2026, 12, 1))
        state2.mark_stage_completed("scan")
        repo.save(state2)

        # List failed runs for the date
        failed = repo.list_failed_runs(date(2026, 12, 1))
        assert len(failed) == 1
        assert failed[0].run_id == "failed-1"
        assert failed[0].error_message == "Network error"

        # List all failed runs (no date filter)
        all_failed = repo.list_failed_runs()
        assert len(all_failed) >= 1

    def test_delete_run_state(self, isolated_db):
        """Delete a run state."""
        repo = RunStateRepository(isolated_db)
        state = DailyRunState(run_id="to-delete", trade_date=date(2026, 12, 2))
        repo.save(state)

        # Verify it exists
        retrieved = repo.get("to-delete")
        assert retrieved is not None

        # Delete it
        result = repo.delete("to-delete")
        assert result is True

        # Verify it's gone
        retrieved = repo.get("to-delete")
        assert retrieved is None

    def test_update_existing_run_state(self, isolated_db):
        """Test updating an existing run state."""
        repo = RunStateRepository(isolated_db)
        state = DailyRunState(run_id="update-test", trade_date=date(2026, 12, 2))
        repo.save(state)

        # Update the state
        state.mark_stage_completed("scan")
        state.error_message = "Some error"
        state.locked = True
        repo.save(state)

        # Retrieve and verify
        retrieved = repo.get("update-test")
        assert retrieved is not None
        assert retrieved.get_stage_status("scan") == StageStatus.COMPLETED
        assert retrieved.error_message == "Some error"
        assert retrieved.locked is True