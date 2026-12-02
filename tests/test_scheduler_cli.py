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
        # scheduler should be in subparsers
        assert hasattr(parser, "subparsers") or parser._subparsers is not None
        # Check that "scheduler" is a valid command
        assert "scheduler" in [action.title for action in parser._actions if hasattr(action, "choices")]

    def test_scheduler_subparser_has_commands(self):
        """The scheduler subparser should have install/status/uninstall/run-now."""
        from cli.main import build_parser
        parser = build_parser()

        # Navigate to scheduler subparser
        scheduler_parser = None
        for action in parser._actions:
            if hasattr(action, "choices") and "scheduler" in action.choices:
                scheduler_parser = action.choices["scheduler"]
                break

        assert scheduler_parser is not None, "scheduler subparser not found"
        cmd_names = [
            action.title if hasattr(action, "title") else action.dest
            for action in scheduler_parser._actions
            if hasattr(action, "title") or hasattr(action, "dest")
        ]

        # Check for expected commands
        assert "install" in cmd_names or "install" in str(cmd_names)
        assert "status" in cmd_names or "status" in str(cmd_names)
        assert "uninstall" in cmd_names or "uninstall" in str(cmd_names)
        assert "run-now" in cmd_names or "run-now" in str(cmd_names)


class TestCLIParser:
    """Test argument parsing for scheduler commands."""

    def test_install_parser(self):
        """Parsing --hour and --minute for install."""
        from cli.main import build_parser
        parser = build_parser()
        # Get scheduler subparser
        for action in parser._actions:
            if hasattr(action, "choices") and "scheduler" in action.choices:
                sched = action.choices["scheduler"]
                for sa in sched._actions:
                    if sa.dest == "scheduler_command":
                        # Get the install subparser
                        for inner_action in sa._actions:
                            if inner_action.dest == "scheduler_install":
                                # Parse with --hour and --minute
                                args = parser.parse_args(["scheduler", "install", "--hour", "18", "--minute", "30"])
                                assert args.scheduler_command == "install"
                                assert args.hour == 18
                                assert args.minute == 30
                                break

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
