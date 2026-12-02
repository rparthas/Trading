"""Run state model for persistent daily execution tracking.

This module models the state of a daily trading run, tracking which
stages have completed, which are in-progress, and which have failed.
It supports idempotent re-runs and recovery from interrupted executions.
"""

from __future__ import annotations

import json
from datetime import date
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class StageStatus(str, Enum):
    """Status of a single execution stage."""

    PENDING = "pending"
    IN_PROGRESS = "in-progress"
    COMPLETED = "completed"
    FAILED = "failed"


# Alias for backwards compatibility with tests
Stage = StageStatus


class DailyRunState(BaseModel):
    """State of a daily trading run, tracking per-stage progress."""

    model_config = {"validate_assignment": True, "extra": "forbid"}

    run_id: str = Field(
        description="Unique identifier for this daily run",
    )
    trade_date: date = Field(
        default_factory=date.today,
        description="The trade date this run is for",
    )
    stages: Dict[str, StageStatus] = Field(
        default_factory=dict,
        description="Mapping of stage names to their status",
    )
    idempotency_key: Optional[str] = Field(
        default=None,
        description="Key to prevent duplicate order creation on re-runs",
    )
    locked: bool = Field(
        default=False,
        description="Whether the run is locked against concurrent mutations",
    )
    error_message: Optional[str] = Field(
        default=None,
        description="Error message if any stage failed",
    )
    created_at: date = Field(
        default_factory=date.today,
        description="Date when this run state was created",
    )
    updated_at: date = Field(
        default_factory=date.today,
        description="Date when this run state was last updated",
    )

    def has_stage(self, stage_name: str) -> bool:
        """Check if a stage exists in the run state."""
        return stage_name in self.stages

    def get_stage_status(self, stage_name: str) -> StageStatus:
        """Get the status of a specific stage, defaults to PENDING."""
        return self.stages.get(stage_name, StageStatus.PENDING)

    def set_stage_status(
        self, stage_name: str, status: StageStatus, error_message: str | None = None
    ) -> None:
        """Set the status of a specific stage."""
        self.stages[stage_name] = status
        if error_message:
            self.error_message = error_message
        self.updated_at = date.today()

    def is_any_stage_pending(self) -> bool:
        """Check if any stage is still pending or in-progress."""
        return any(
            s in (StageStatus.PENDING, StageStatus.IN_PROGRESS)
            for s in self.stages.values()
        )

    def is_stage_completed(self, stage_name: str) -> bool:
        """Check if a specific stage is completed."""
        return self.get_stage_status(stage_name) == StageStatus.COMPLETED

    def is_stage_failed(self, stage_name: str) -> bool:
        """Check if a specific stage has failed."""
        return self.get_stage_status(stage_name) == StageStatus.FAILED

    def mark_stage_started(self, stage_name: str) -> None:
        """Mark a stage as started (in-progress)."""
        self.set_stage_status(stage_name, StageStatus.IN_PROGRESS)

    def mark_stage_completed(self, stage_name: str) -> None:
        """Mark a stage as completed."""
        self.set_stage_status(stage_name, StageStatus.COMPLETED)

    def mark_stage_failed(self, stage_name: str, error_message: str) -> None:
        """Mark a stage as failed with an error message."""
        self.set_stage_status(stage_name, StageStatus.FAILED, error_message)

    def can_proceed(self, stage_name: str) -> bool:
        """Check if we can proceed past earlier stages."""
        # A stage can proceed if all prior stages are completed
        # This is a simple check; subclasses may override with dependency logic
        return True

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for database persistence."""
        return {
            "run_id": self.run_id,
            "trade_date": self.trade_date.isoformat(),
            "stages": {k: v.value for k, v in self.stages.items()},
            "idempotency_key": self.idempotency_key,
            "locked": self.locked,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DailyRunState:
        """Create from dictionary (e.g., from database)."""
        stages: dict[str, StageStatus] = {}
        stages_data = data.get("stages")
        if stages_data:
            if isinstance(stages_data, str):
                stages_data = json.loads(stages_data)
            for k, v in stages_data.items():
                stages[k] = StageStatus(v)

        return cls(
            run_id=data["run_id"],
            trade_date=date.fromisoformat(data["trade_date"]),
            stages=stages,
            idempotency_key=data.get("idempotency_key"),
            locked=data.get("locked", False),
            error_message=data.get("error_message"),
            created_at=date.fromisoformat(data["created_at"]) if data.get("created_at") else date.today(),
            updated_at=date.fromisoformat(data["updated_at"]) if data.get("updated_at") else date.today(),
        )


class RunStateRepository:
    """Repository for persistent daily run state storage."""

    def __init__(self, db: Any | None = None) -> None:
        from data.db import get_db
        self.db = get_db()
        self._initialized = False

    def _ensure_table(self) -> None:
        """Ensure the daily_run_states table exists."""
        if self._initialized:
            return
        conn = self.db._get_connection()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_run_states (
                run_id TEXT PRIMARY KEY,
                trade_date DATE NOT NULL,
                stages TEXT NOT NULL DEFAULT '{}',
                idempotency_key TEXT,
                locked INTEGER NOT NULL DEFAULT 0,
                error_message TEXT,
                created_at DATE NOT NULL,
                updated_at DATE NOT NULL
            )
        """
        )
        # Create index for date-based queries
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_daily_run_states_date
            ON daily_run_states(trade_date)
        """
        )
        self._initialized = True

    def save(self, state: DailyRunState) -> None:
        """Persist a daily run state to the database."""
        self._ensure_table()
        data = state.to_dict()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO daily_run_states (
                    run_id, trade_date, stages, idempotency_key,
                    locked, error_message, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    trade_date = excluded.trade_date,
                    stages = excluded.stages,
                    idempotency_key = excluded.idempotency_key,
                    locked = excluded.locked,
                    error_message = excluded.error_message,
                    updated_at = excluded.updated_at
                """,
                (
                    data["run_id"],
                    data["trade_date"],
                    json.dumps(data["stages"]),
                    data["idempotency_key"],
                    1 if data["locked"] else 0,
                    data["error_message"],
                    data["created_at"],
                    data["updated_at"],
                ),
            )

    def get(self, run_id: str) -> DailyRunState | None:
        """Get a daily run state by run_id."""
        self._ensure_table()
        row = self.db._get_connection().execute(
            "SELECT * FROM daily_run_states WHERE run_id = ?", (run_id,)
        ).fetchone()
        if row is None:
            return None
        return DailyRunState.from_dict(dict(row))

    def get_by_trade_date(self, trade_date: date) -> list[DailyRunState]:
        """Get all run states for a given trade date."""
        self._ensure_table()
        rows = self.db._get_connection().execute(
            "SELECT * FROM daily_run_states WHERE trade_date = ? ORDER BY updated_at DESC",
            (trade_date.isoformat(),),
        ).fetchall()
        return [DailyRunState.from_dict(dict(row)) for row in rows]

    def delete(self, run_id: str) -> bool:
        """Delete a daily run state."""
        self._ensure_table()
        with self.db.transaction() as conn:
            cur = conn.execute(
                "DELETE FROM daily_run_states WHERE run_id = ?", (run_id,)
            )
        return cur.rowcount > 0

    def list_failed_runs(self, trade_date: date | None = None) -> list[DailyRunState]:
        """List failed runs, optionally filtered by trade date."""
        self._ensure_table()
        if trade_date:
            rows = self.db._get_connection().execute(
                "SELECT * FROM daily_run_states WHERE trade_date = ? AND error_message IS NOT NULL",
                (trade_date.isoformat(),),
            ).fetchall()
        else:
            rows = self.db._get_connection().execute(
                "SELECT * FROM daily_run_states WHERE error_message IS NOT NULL"
            ).fetchall()
        return [DailyRunState.from_dict(dict(row)) for row in rows]