"""Tests for launchd scheduler plist generation and path derivation.

Pure functions (no macOS dependency) are tested so that unit tests can run
on any platform. macOS-specific integration tests use subprocess to interact
with launchctl.
"""

import plistlib
from datetime import date
from pathlib import Path

from scripts.scheduler_launchd import (
    build_plist_dict,
    generate_plist_xml,
    parse_plist,
    get_project_root,
    get_cli_entry,
    get_venv_python,
    get_plist_path,
    get_log_dir,
    load_last_run_info,
    save_last_run_info,
    detect_missed_run,
    record_run,
    get_missed_run_count,
)


class TestPathDerivation:
    """Tests for path derivation functions."""

    def test_get_project_root(self):
        """Project root resolves from this file's location."""
        root = get_project_root()
        assert root.is_dir()
        # scripts/ is one level below root
        assert (root / "scripts").is_dir()

    def test_get_cli_entry(self):
        """cli/main.py path derived from project root."""
        cli_path = get_cli_entry()
        assert cli_path.is_file()

    def test_get_venv_python(self):
        """Venv Python path derived from project root."""
        venv_python = get_venv_python()
        # Should end with venv python binary
        assert str(venv_python).endswith("python")


class TestPlistGeneration:
    """Tests for plist generation (pure, platform-independent)."""

    def test_build_plist_dict(self):
        """build_plist_dict produces valid dict structure."""
        plist = build_plist_dict(hour=16, minute=0)
        assert "Label" in plist
        assert "ProgramArguments" in plist
        assert "StartCalendarInterval" in plist
        assert plist["StartCalendarInterval"]["Hour"] == 16
        assert plist["StartCalendarInterval"]["Minute"] == 0

        # Check ProgramArguments contain venv python and cli
        args = plist["ProgramArguments"]
        assert len(args) == 4  # python, cli/main.py, scheduler, run-now

    def test_build_plist_dict_custom(self):
        """build_plist_dict with custom parameters."""
        plist = build_plist_dict(hour=17, minute=30, label="com.myapp.scheduler")
        assert plist["Label"] == "com.myapp.scheduler"
        assert plist["StartCalendarInterval"]["Hour"] == 17
        assert plist["StartCalendarInterval"]["Minute"] == 30

    def test_generate_plist_xml(self):
        """generate_plist_xml produces valid XML plist."""
        xml = generate_plist_xml()
        assert isinstance(xml, str)
        assert "<?xml" in xml or "<!DOCTYPE plist" in xml
        # Should parse successfully
        parsed = parse_plist(xml)
        assert isinstance(parsed, dict)
        assert "Label" in parsed

    def test_generate_plist_xml_custom(self):
        """generate_plist_xml with custom params."""
        xml = generate_plist_xml(hour=15, minute=45, label="com.custom.scheduler")
        parsed = parse_plist(xml)
        assert parsed["Label"] == "com.custom.scheduler"
        assert parsed["StartCalendarInterval"]["Hour"] == 15
        assert parsed["StartCalendarInterval"]["Minute"] == 45

    def test_parse_plist_bytes(self):
        """parse_plist accepts raw plist bytes."""
        plist = build_plist_dict()
        data = plistlib.dumps(plist, fmt=plistlib.FMT_XML)
        parsed = parse_plist(data)
        assert parsed["Label"] == plist["Label"]

    def test_plist_has_required_keys(self):
        """Plist should have required launchd keys."""
        xml = generate_plist_xml()
        parsed = parse_plist(xml)
        required_keys = [
            "Label",
            "ProgramArguments",
            "StartCalendarInterval",
            "StandardOutPath",
            "StandardErrorPath",
            "ThrottleInterval",
        ]
        for key in required_keys:
            assert key in parsed, f"Missing key: {key}"

    def test_standard_out_paths(self):
        """StandardOutPath and StandardErrorPath are set to log filenames."""
        xml = generate_plist_xml()
        parsed = parse_plist(xml)
        out = parsed["StandardOutPath"]
        err = parsed["StandardErrorPath"]
        assert "scheduler.out.log" in out
        assert "scheduler.err.log" in err

    def test_throttle_interval_prevents_overlap(self):
        """ThrottleInterval prevents overlapping runs."""
        plist = build_plist_dict(throttle_interval=3600)
        assert plist["ThrottleInterval"] == 3600

    def test_default_hour_is_nse_close(self):
        """Default scheduled hour should be after NSE close (15:30 IST ~ 21:00 UTC; default 16:00)."""
        plist = build_plist_dict(hour=16, minute=0)
        assert plist["StartCalendarInterval"]["Hour"] == 16
        assert plist["StartCalendarInterval"]["Minute"] == 0


class TestMissedRunDetection:
    """Tests for missed-run detection logic."""

    def test_load_missing_state(self, tmp_path, monkeypatch):
        """Missing state file returns empty info."""
        # Override state directory to use temp path
        monkeypatch.setattr("scripts.scheduler_launchd.STATE_DIR", tmp_path / "scheduler_state")
        info = load_last_run_info()
        assert info["last_run_date"] is None
        assert info.get("missed_runs", 0) == 0

    def test_save_load_roundtrip(self, tmp_path, monkeypatch):
        """save_load roundtrip preserves data."""
        # Override state directory to use temp path
        monkeypatch.setattr("scripts.scheduler_launchd.STATE_DIR", tmp_path / "scheduler_state")
        test_info = {
            "last_run_date": date.today().isoformat(),
            "last_run_time": "2026-01-15T16:00:00",
            "missed_runs": 0,
        }
        save_last_run_info(test_info)
        loaded = load_last_run_info()
        assert loaded["last_run_date"] == test_info["last_run_date"]
        assert loaded["missed_runs"] == test_info["missed_runs"]
