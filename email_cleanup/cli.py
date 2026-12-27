"""Command-line interface for the scheduled email cleanup agent."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from email_cleanup.config import DEFAULT_CONFIG_PATH, ConfigError, load_config
from email_cleanup.credentials import CredentialError, load_credentials, parse_dry_run
from email_cleanup.gmail_client import GmailClient, GmailClientError
from email_cleanup.runner import run_cleanup


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Scan Gmail for high-volume promotional mail and optionally apply "
            "non-destructive cleanup actions. Dry-run is the default."
        )
    )
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Path to cleanup_rules.yaml",
    )
    parser.add_argument(
        "--report",
        default="email-cleanup-report.md",
        help="Markdown report output path",
    )
    parser.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        default=None,
        help="Force dry-run mode (report only)",
    )
    parser.add_argument(
        "--apply",
        dest="dry_run",
        action="store_false",
        help="Apply configured non-destructive actions (overrides DRY_RUN)",
    )
    return parser


def resolve_dry_run(cli_value: bool | None) -> bool:
    if cli_value is not None:
        return cli_value
    return parse_dry_run(os.environ.get("DRY_RUN"), default=True)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    dry_run = resolve_dry_run(args.dry_run)

    try:
        config = load_config(Path(args.config))
        credentials = load_credentials()
        client = GmailClient.from_credentials(credentials)
        report, markdown = run_cleanup(
            client,
            config,
            dry_run=dry_run,
            report_path=Path(args.report),
        )
    except (ConfigError, CredentialError, GmailClientError) as exc:
        print(f"Email cleanup failed: {exc}", file=sys.stderr)
        return 1

    print(markdown)
    if report.errors:
        print(
            f"Email cleanup finished with {len(report.errors)} apply error(s).",
            file=sys.stderr,
        )
        return 1
    mode = "dry-run" if report.dry_run else "apply"
    print(
        f"Email cleanup {mode} complete: scanned={report.scanned} "
        f"candidates={report.candidates} applied={report.applied}",
        file=sys.stderr,
    )
    return 0
