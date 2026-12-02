"""Configuration for the daily trading scheduler / run-daily execution.

This module exposes a simple dataclass describing how ``trading run-daily``
should be scheduled and what guards prevent overlapping runs.  Values can be
overridden by environment variables (e.g. ``TRADING_RUN_TIME``) via the
settings loader.

Typical usage::

    from config.scheduler import SchedulerConfig, load_scheduler_config
    cfg = load_scheduler_config()
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class SchedulerConfig:
    """Scheduling configuration for the daily EOD workflow."""
    enabled: bool = True
    run_time: str = "15:45"          # after NSE close; adjust to your timezone
    timezone: str = "Asia/Kolkata"
    max_concurrent_runs: int = 1     # only one run at a time
    lock_path: Path = Path("data/cache/daily_run.lock")   # file‑based lock
    stale_after_minutes: int = 120    # consider a run stale if no new run > X min ago
    recovery_enabled: bool = True    # allow resuming after interruption


def load_scheduler_config() -> SchedulerConfig:
    """Return default scheduling configuration.

    In production this could read from YAML files under ``config/``;
    for now it returns the defaults defined above.
    """
    return SchedulerConfig()
