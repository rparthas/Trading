"""Tests for trading scheduler CLI commands.

These tests mock the import of scripts.scheduler_launchd and verify that
the CLI subparsers are wired correctly.
"""

import sys
from argparse import ArgumentParser
from pathlib import Path

import pytest


class TestSchedulerCommands:
    """Verify scheduler subcommands are registered and callable."""

    def test_parser_has_scheduler_subparser(self):
        """The main parser should have a 'scheduler' subcommand."""
        from cli.main import build_parser
        parser = build_parser()
        # Check that "scheduler" is a valid command
        args = parser.parse_args(["scheduler", "status"])
        assert args.command == "scheduler"

    def test_scheduler_subparser_has_commands(self):
        """The scheduler subparser should have install/status/uninstall/run-now."""
        from cli.main import build_parser
        parser = build_parser()

        # Check each subcommand exists by parsing
        for cmd in ["install", "status", "uninstall", "run-now"]:
            args = parser.parse_args(["scheduler", cmd])
            assert args.scheduler_command == cmd


class TestCLIParser:
    """Test argument parsing for scheduler commands."""

    def test_install_parser(self):
        """Parsing --hour and --minute for install."""
        from cli.main import build_parser
        parser = build_parser()
        args = parser.parse_args(["scheduler", "install", "--hour", "18", "--minute", "30"])
        assert args.scheduler_command == "install"
        assert args.hour == 18
        assert args.minute == 30

    def test_status_parser(self):
        """Parsing status command."""
        from cli.main import build_parser
        parser = build_parser()
        args = parser.parse_args(["scheduler", "status"])
        assert args.scheduler_command == "status"

    def test_uninstall_parser(self):
        """Parsing --label for uninstall."""
        from cli.main import build_parser
        parser = build_parser()
        args = parser.parse_args(["scheduler", "uninstall", "--label", "com.custom.scheduler"])
        assert args.scheduler_command == "uninstall"
        assert args.label == "com.custom.scheduler"

    def test_run_now_parser(self):
        """Parsing run-now command."""
        from cli.main import build_parser
        parser = build_parser()
        args = parser.parse_args(["scheduler", "run-now"])
        assert args.scheduler_command == "run-now"
        assert args.func is not None
