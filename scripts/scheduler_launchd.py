"""macOS launchd scheduler for the Trading Analyst Agent.

This module handles generation, installation, status checking, and
uninstallation of launchd plist files for automated EOD trading runs.

All paths are derived relative to the project root so the configuration
works on any machine without hardcoded absolute paths.

Requires macOS (darwin) for launchd; pure functions (path derivation,
plist generation/parsing) are platform-independent and testable anywhere.
"""

from __future__ import annotations

import plistlib
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LAUNCHD_LABEL = "com.tradinganalyst.scheduler"
DEFAULT_HOUR = 16   # 16:00 IST (after NSE close at 15:30 IST)
DEFAULT_MINUTE = 0
DEFAULT_THROTTLE_INTERVAL = 3600  # seconds between launches


# ---------------------------------------------------------------------------
# Path derivation (pure functions — no macOS dependency)
# ---------------------------------------------------------------------------

def get_project_root() -> Path:
    """Return the project root directory.

    Derived from this file's location: scripts/ is one level below root.
    Falls back to resolving from PYTHONPATH / cli.main location.
    """
    # This file is at scripts/scheduler_launchd.py
    # Project root is parent of scripts/
    root = Path(__file__).resolve().parent.parent
    return root


def get_cli_entry() -> Path:
    """Return the path to cli/main.py relative to project root."""
    return get_project_root() / "cli" / "main.py"


def get_venv_python() -> Path:
    """Return the project Python executable path.

    Prefers .venv/bin/python; falls back to sys.executable or "python3".
    """
    venv_python = get_project_root() / ".venv" / "bin" / "python"
    if venv_python.exists():
        return venv_python
    import sys
    if sys.executable and Path(sys.executable).exists():
        return Path(sys.executable)
    return Path("python3")


def get_plist_path(label: str | None = None) -> Path:
    """Return the full path to the launchd plist file.

    Installed at ~/Library/LaunchAgents/<label>.plist (user-level LaunchAgent).
    """
    label = label or LAUNCHD_LABEL
    home = Path.home()
    return home / "Library" / "LaunchAgents" / f"{label}.plist"


def get_log_dir() -> Path:
    """Return the log directory for scheduler stdout/stderr logs."""
    return get_project_root() / "data" / "logs"


# ---------------------------------------------------------------------------
# Plist generation / parsing (pure functions — platform-independent)
# ---------------------------------------------------------------------------

def build_plist_dict(
    hour: int = DEFAULT_HOUR,
    minute: int = DEFAULT_MINUTE,
    throttle_interval: int = DEFAULT_THROTTLE_INTERVAL,
    label: str = LAUNCHD_LABEL,
    log_dir: Path | None = None,
) -> dict[str, Any]:
    """Build a launchd plist dictionary for the scheduler.

    Parameters
    ----------
    hour, minute:
        Hour and minute (24-hour) to run daily. Default 16:00 IST
        (after NSE session close).
    throttle_interval:
        Minimum seconds between launchd launches (prevents overlapping runs).
    label:
        Launchd service label.
    log_dir:
        Directory for stdout/stderr logs. Defaults to
        project_root/data/logs.
    """
    python_path = get_venv_python()
    cli_entry = get_cli_entry()
    log_dir = log_dir or get_log_dir()

    plist: dict[str, Any] = {
        "Label": label,
        "ProgramArguments": [
            str(python_path),
            str(cli_entry),
            "scheduler",
            "run-now",
        ],
        "StartCalendarInterval": {
            "Hour": hour,
            "Minute": minute,
        },
        "StandardOutPath": str(log_dir / "scheduler.out.log"),
        "StandardErrorPath": str(log_dir / "scheduler.err.log"),
        "ThrottleInterval": throttle_interval,
        "RunAtLoad": True,
        "KeepAlive": False,
        "AbandonProcessGroup": False,
        "ExitTimeout": 3600,
    }
    return plist


def generate_plist_xml(
    hour: int = DEFAULT_HOUR,
    minute: int = DEFAULT_MINUTE,
    throttle_interval: int = DEFAULT_THROTTLE_INTERVAL,
    label: str = LAUNCHD_LABEL,
    log_dir: Path | None = None,
) -> str:
    """Generate an XML plist string for the launchd scheduler."""
    plist_dict = build_plist_dict(
        hour=hour,
        minute=minute,
        throttle_interval=throttle_interval,
        label=label,
        log_dir=log_dir,
    )
    return plistlib.dumps(plist_dict, fmt=plistlib.FMT_XML).decode("utf-8")


def parse_plist(data: bytes | str) -> dict[str, Any]:
    """Parse plist XML/bytes into a Python dict.

    Works on any platform using stdlib plistlib.
    """
    if isinstance(data, str):
        data = data.encode("utf-8")
    return plistlib.loads(data)


# ---------------------------------------------------------------------------
# Install / uninstall / status / run-now
# ---------------------------------------------------------------------------

def install(
    hour: int = DEFAULT_HOUR,
    minute: int = DEFAULT_MINUTE,
    throttle_interval: int = DEFAULT_THROTTLE_INTERVAL,
    label: str = LAUNCHD_LABEL,
    log_dir: Path | None = None,
) -> bool:
    """Install the launchd scheduler plist.

    Writes the plist to ~/Library/LaunchAgents/<label>.plist and loads it
    via ``launchctl``. Returns True on success.
    """
    if sys.platform != "darwin":
        print("ERROR: launchd scheduler requires macOS (darwin).", file=sys.stderr)
        return False

    plist_path = get_plist_path(label)
    plist_path.parent.mkdir(parents=True, exist_ok=True)

    log_dir = log_dir or get_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)

    xml = generate_plist_xml(
        hour=hour,
        minute=minute,
        throttle_interval=throttle_interval,
        label=label,
        log_dir=log_dir,
    )

    plist_path.write_text(xml)
    print(f"Plist written to {plist_path}")

    # Load into launchd
    try:
        result = subprocess.run(
            ["launchctl", "load", str(plist_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            print(f"Scheduler installed and loaded: {label}")
            return True
        else:
            # May already be loaded; try unload+load
            print(f"Launchctl load returned {result.returncode}: {result.stderr.strip()}", file=sys.stderr)
            result2 = subprocess.run(
                ["launchctl", "unload", str(plist_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            result3 = subprocess.run(
                ["launchctl", "load", str(plist_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            if result3.returncode == 0:
                print(f"Scheduler reinstalled: {label}")
                return True
            print(f"Failed to load scheduler: {result3.stderr.strip()}", file=sys.stderr)
            return False
    except FileNotFoundError:
        print("ERROR: launchctl not found (not on macOS?).", file=sys.stderr)
        return False


def uninstall(label: str = LAUNCHD_LABEL) -> bool:
    """Uninstall the launchd scheduler.

    Unloads from launchd and removes the plist file.
    Returns True on success.
    """
    plist_path = get_plist_path(label)

    # Unload from launchd
    try:
        subprocess.run(
            ["launchctl", "unload", str(plist_path)],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        print("WARNING: launchctl not found; skipping unload.", file=sys.stderr)

    # Remove plist file
    if plist_path.exists():
        plist_path.unlink()
        print(f"Removed plist: {plist_path}")
    else:
        print(f"Plist not found: {plist_path}")

    return True


def status(label: str = LAUNCHD_LABEL) -> dict[str, Any]:
    """Return scheduler status information.

    Checks whether the plist exists and whether launchd knows about it.
    Returns a dict with installation details.
    """
    plist_path = get_plist_path(label)
    info: dict[str, Any] = {
        "label": label,
        "plist_path": str(plist_path),
        "installed": plist_path.exists(),
        "loaded": False,
        "hour": None,
        "minute": None,
        "last_run": None,
    }

    if plist_path.exists():
        try:
            plist_data = parse_plist(plist_path.read_bytes())
            sci = plist_data.get("StartCalendarInterval", {})
            info["hour"] = sci.get("Hour")
            info["minute"] = sci.get("Minute")
        except Exception as exc:  # noqa: BLE001
            info["plist_error"] = str(exc)

    # Check if loaded via launchctl
    if sys.platform == "darwin":
        try:
            result = subprocess.run(
                ["launchctl", "list"],
                capture_output=True,
                text=True,
                check=False,
            )
            if label in result.stdout:
                info["loaded"] = True
        except FileNotFoundError:
            pass

    return info


def run_now(label: str = LAUNCHD_LABEL) -> int:
    """Run the scheduler immediately (equivalent to `trading scheduler run-now`).

    Executes `trading run-daily` directly via the project Python.
    Returns the exit code of the subprocess.
    """
    python_path = get_venv_python()
    cli_entry = get_cli_entry()

    cmd = [
        str(python_path),
        str(cli_entry),
        "scheduler",
        "run-now",
    ]

    print(f"Running scheduler immediately: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=False)
    return result.returncode


# ---------------------------------------------------------------------------
# Missed-run detection (state-based)
# ---------------------------------------------------------------------------

STATE_DIR = get_project_root() / "data" / "scheduler_state"


def get_state_dir() -> Path:
    """Return the scheduler state directory."""
    return STATE_DIR


def load_last_run_info() -> dict[str, Any]:
    """Load last run information from state file.

    Returns dict with keys:
      - last_run_date: date or None
      - last_run_time: str or None
      - missed_runs: int
    """
    state_file = get_state_dir() / "last_run.json"
    if not state_file.exists():
        return {"last_run_date": None, "last_run_time": None, "missed_runs": 0}
    try:
        import json
        data = json.loads(state_file.read_text())
        return data
    except Exception:  # noqa: BLE001
        return {"last_run_date": None, "last_run_time": None, "missed_runs": 0}


def save_last_run_info(info: dict[str, Any]) -> None:
    """Save last run information to state file."""
    import json
    state_dir = get_state_dir()
    state_dir.mkdir(parents=True, exist_ok=True)
    state_file = state_dir / "last_run.json"
    state_file.write_text(json.dumps(info, indent=2, default=str))


def detect_missed_run(hour: int = DEFAULT_HOUR, minute: int = DEFAULT_MINUTE) -> bool:
    """Detect if a scheduled run was missed.

    Compares last run date/time against today's scheduled time.
    If today's scheduled time has passed and we haven't run today,
    a run was missed (e.g., due to system downtime).

    Returns True if a missed run should be recovered.
    """
    info = load_last_run_info()
    last_run_date = info.get("last_run_date")
    today = date.today()

    # If never run, nothing to detect
    if last_run_date is None:
        return False

    try:
        last_date = date.fromisoformat(last_run_date)
    except (ValueError, TypeError):
        return False

    # If last run was today, no missed run
    if last_date == today:
        return False

    # Check if today's scheduled time has already passed
    now = datetime.now()
    scheduled_today = datetime.combine(today, datetime.min.time().replace(hour=hour, minute=minute))
    if now >= scheduled_today:
        # Scheduled time has passed today and we haven't run
        return True

    return False


def record_run(success: bool = True) -> None:
    """Record that a run just completed."""
    import json
    from datetime import datetime

    info = load_last_run_info()
    now = datetime.now()
    info["last_run_date"] = date.today().isoformat()
    info["last_run_time"] = now.isoformat()
    if not success:
        info["missed_runs"] = info.get("missed_runs", 0) + 1
    else:
        info["missed_runs"] = 0
    save_last_run_info(info)


def get_missed_run_count() -> int:
    """Return the number of detected missed runs."""
    info = load_last_run_info()
    return info.get("missed_runs", 0)


def main(args=None) -> int:
    """CLI entry point for scheduler commands: install, status, uninstall, run-now."""
    import argparse

    # Handle argparse.Namespace input (from cli.main dispatch)
    if args is not None and not isinstance(args, list):
        # Extract command and options from namespace
        cmd = getattr(args, "scheduler_command", None)
        if cmd is None:
            cmd = getattr(args, "command", None)
        if cmd is None:
            print("ERROR: no command specified", file=sys.stderr)
            return 1
        if cmd == "install":
            hour = getattr(args, "hour", DEFAULT_HOUR)
            minute = getattr(args, "minute", DEFAULT_MINUTE)
            ok = install(hour=hour, minute=minute)
            return 0 if ok else 1
        elif cmd == "status":
            info = status()
            if info.get("installed"):
                print(f"Scheduler installed: {info.get('label')}")
            else:
                print("Scheduler not installed")
            return 0
        elif cmd == "uninstall":
            label = getattr(args, "label", LAUNCHD_LABEL)
            ok = uninstall(label=label)
            if ok:
                print("Scheduler uninstalled")
            return 0
        elif cmd == "run-now":
            return run_now()
        return 0

    # Parse list input
    parser = argparse.ArgumentParser(prog="trading scheduler")
    sub = parser.add_subparsers(dest="command", required=True)

    p_install = sub.add_parser("install", help="Install launchd job")
    p_install.add_argument("--hour", type=int, default=DEFAULT_HOUR, help="Hour to run (0-23)")
    p_install.add_argument("--minute", type=int, default=DEFAULT_MINUTE, help="Minute to run (0-59)")

    p_status = sub.add_parser("status", help="Check scheduler status")

    p_uninstall = sub.add_parser("uninstall", help="Uninstall launchd job")

    p_run_now = sub.add_parser("run-now", help="Run daily workflow immediately")

    parsed = parser.parse_args(args)

    if parsed.command == "install":
        ok = install(hour=parsed.hour, minute=parsed.minute)
        return 0 if ok else 1
    elif parsed.command == "status":
        info = status()
        if info.get("installed"):
            print(f"Scheduler installed: {info.get('label')}")
        else:
            print("Scheduler not installed")
        return 0
    elif parsed.command == "uninstall":
        ok = uninstall()
        if ok:
            print("Scheduler uninstalled")
        return 0
    elif parsed.command == "run-now":
        return run_now()

    return 0
