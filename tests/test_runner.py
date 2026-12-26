"""Dry-run vs apply behavior, plus credential and config loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from email_cleanup.config import load_config
from email_cleanup.credentials import CredentialError, load_credentials, parse_dry_run
from email_cleanup.runner import run_cleanup
from tests.conftest import FIXED_NOW, FakeMailboxClient, make_message


def _inbox_fixture() -> list:
    promo = [
        make_message(
            message_id=f"promo-{index}",
            sender_email="blast@shop.test",
            subject=f"Weekend sale {index}",
            labels=("INBOX", "CATEGORY_PROMOTIONS"),
            unread=True,
            age_days=10,
        )
        for index in range(3)
    ]
    protected = make_message(
        message_id="invoice-1",
        sender_email="blast@shop.test",
        subject="Your invoice for order 99",
        labels=("INBOX", "CATEGORY_PROMOTIONS"),
        unread=True,
        age_days=40,
    )
    starred = make_message(
        message_id="star-1",
        sender_email="blast@shop.test",
        subject="Weekend sale starred",
        labels=("INBOX", "CATEGORY_PROMOTIONS", "STARRED"),
    )
    allowlisted = make_message(
        message_id="keep-1",
        sender_email="keep@example.com",
        subject="Newsletter you asked to keep",
        labels=("INBOX", "CATEGORY_UPDATES"),
        unread=True,
        age_days=90,
    )
    blocked = make_message(
        message_id="block-1",
        sender_email="spam-deals@promo.test",
        subject="Hello from a blocked sender",
        labels=("INBOX",),
    )
    ordinary = make_message(
        message_id="plain-1",
        sender_email="friend@example.com",
        subject="Lunch tomorrow?",
    )
    return [*promo, protected, starred, allowlisted, blocked, ordinary]


def test_dry_run_reports_candidates_without_mutating_mailbox(sample_config) -> None:
    client = FakeMailboxClient(_inbox_fixture())
    report, markdown = run_cleanup(
        client, sample_config, dry_run=True, now=FIXED_NOW
    )

    assert report.dry_run is True
    assert report.scanned == 8
    assert report.candidates >= 4
    assert report.applied == 0
    assert report.skipped_apply == report.candidates
    assert client.actions == []
    assert client.deleted_ids == []
    assert "DRY RUN" in markdown
    assert "blast@shop.test" in markdown
    assert report.exclusion_counts["bills_invoices_receipts"] == 1
    assert report.exclusion_counts["starred"] == 1
    assert report.exclusion_counts["allowlist"] == 1


def test_apply_mode_archives_or_trashes_only_safe_candidates(sample_config) -> None:
    client = FakeMailboxClient(_inbox_fixture())
    report, markdown = run_cleanup(
        client, sample_config, dry_run=False, now=FIXED_NOW
    )

    acted_ids = {message_id for message_id, _action, _label in client.actions}
    assert report.dry_run is False
    assert report.applied == report.candidates
    assert "invoice-1" not in acted_ids
    assert "star-1" not in acted_ids
    assert "keep-1" not in acted_ids
    assert "plain-1" not in acted_ids
    assert "block-1" in acted_ids
    assert {"promo-0", "promo-1", "promo-2"} <= acted_ids
    assert client.deleted_ids == []
    assert all(action in {"archive", "label", "trash"} for _id, action, _label in client.actions)
    assert "never permanently deleted" in markdown.lower()

    actions_by_id = {message_id: action for message_id, action, _label in client.actions}
    assert actions_by_id["block-1"] == "trash"
    assert actions_by_id["promo-0"] == "archive"


def test_apply_mode_never_hard_deletes(sample_config) -> None:
    client = FakeMailboxClient(_inbox_fixture())
    run_cleanup(client, sample_config, dry_run=False, now=FIXED_NOW)
    assert client.deleted_ids == []
    assert not hasattr(client, "batch_delete")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, True),
        ("", True),
        ("true", True),
        ("TRUE", True),
        ("yes", True),
        ("false", False),
        ("0", False),
        ("no", False),
        ("off", False),
    ],
)
def test_parse_dry_run_defaults_to_safe_mode(raw: str | None, expected: bool) -> None:
    assert parse_dry_run(raw) is expected


def test_load_credentials_prefers_gmail_names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GMAIL_CLIENT_ID", "gmail-id")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "gmail-secret")
    monkeypatch.setenv("GMAIL_REFRESH_TOKEN", "gmail-refresh")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "google-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "google-secret")
    creds = load_credentials()
    assert creds.client_id == "gmail-id"
    assert creds.client_secret == "gmail-secret"
    assert creds.refresh_token == "gmail-refresh"
    assert creds.client_id_source == "GMAIL_CLIENT_ID"


def test_load_credentials_falls_back_to_google_convention(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GMAIL_CLIENT_ID", raising=False)
    monkeypatch.delenv("GMAIL_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("GMAIL_REFRESH_TOKEN", raising=False)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "google-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "google-secret")
    monkeypatch.setenv("GOOGLE_REFRESH_TOKEN", "google-refresh")
    creds = load_credentials()
    assert creds.client_id == "google-id"
    assert creds.client_id_source == "GOOGLE_CLIENT_ID"
    assert creds.refresh_token_source == "GOOGLE_REFRESH_TOKEN"


def test_load_credentials_requires_refresh_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GMAIL_CLIENT_ID", "gmail-id")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "gmail-secret")
    monkeypatch.delenv("GMAIL_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("GOOGLE_REFRESH_TOKEN", raising=False)
    with pytest.raises(CredentialError, match="GMAIL_REFRESH_TOKEN"):
        load_credentials()


def test_repo_cleanup_rules_load(repo_config_path: Path) -> None:
    config = load_config(repo_config_path)
    assert config.default_action == "archive"
    assert config.label_name == "Revvel/Cleanup"
    assert {rule.match for rule in config.rules} == {
        "high_volume_promotional",
        "old_unread_marketing",
        "blocklist",
    }
    assert all(rule.action in {"archive", "label", "trash"} for rule in config.rules)
