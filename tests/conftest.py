"""Shared fixtures for email cleanup unit tests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from email_cleanup.config import CleanupConfig, CleanupRule
from email_cleanup.models import CleanupAction, InboxMessage

FIXED_NOW = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)


def make_message(
    *,
    message_id: str,
    sender_email: str,
    subject: str,
    snippet: str = "",
    labels: tuple[str, ...] = ("INBOX",),
    unread: bool = False,
    age_days: int = 1,
    list_unsubscribe: str = "",
    sender: str | None = None,
) -> InboxMessage:
    label_ids = list(labels)
    if unread and "UNREAD" not in label_ids:
        label_ids.append("UNREAD")
    received = FIXED_NOW.timestamp() - (age_days * 86400)
    display = sender or f"Sender <{sender_email}>"
    return InboxMessage(
        id=message_id,
        thread_id=f"thread-{message_id}",
        sender=display,
        sender_email=sender_email.lower(),
        subject=subject,
        snippet=snippet,
        label_ids=tuple(label_ids),
        internal_date_ms=int(received * 1000),
        list_unsubscribe=list_unsubscribe,
    )


@pytest.fixture
def sample_config() -> CleanupConfig:
    return CleanupConfig(
        query="in:inbox",
        max_messages=300,
        page_size=100,
        high_volume_min_messages=3,
        old_unread_marketing_days=30,
        default_action="archive",
        label_name="Revvel/Cleanup",
        allowlist_senders=frozenset({"keep@example.com"}),
        blocklist_senders=frozenset({"spam-deals@promo.test"}),
        promotional_labels=frozenset({"CATEGORY_PROMOTIONS", "CATEGORY_UPDATES"}),
        newsletter_domains=frozenset({"substack.com", "mailchimp.com"}),
        subject_keywords=("unsubscribe", "newsletter", "sale"),
        rules=(
            CleanupRule(
                name="high_volume_promotional",
                match="high_volume_promotional",
                action="archive",
            ),
            CleanupRule(
                name="old_unread_marketing",
                match="old_unread_marketing",
                action="archive",
            ),
            CleanupRule(
                name="blocklisted_senders",
                match="blocklist",
                action="trash",
            ),
        ),
    )


class FakeMailboxClient:
    def __init__(self, messages: list[InboxMessage]) -> None:
        self.messages = messages
        self.actions: list[tuple[str, CleanupAction, str]] = []
        self.deleted_ids: list[str] = []

    def list_inbox_messages(
        self, query: str, max_messages: int, page_size: int
    ) -> list[InboxMessage]:
        return list(self.messages[:max_messages])

    def apply_action(
        self, message_id: str, action: CleanupAction, label_name: str
    ) -> None:
        if action not in {"archive", "label", "trash"}:
            raise AssertionError(f"Unexpected action {action}")
        self.actions.append((message_id, action, label_name))

    def hard_delete(self, message_id: str) -> None:
        self.deleted_ids.append(message_id)


@pytest.fixture
def repo_config_path() -> Path:
    return Path(__file__).resolve().parents[1] / "config" / "cleanup_rules.yaml"
