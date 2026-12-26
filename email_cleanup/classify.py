"""Classify inbox messages against promotional signals and cleanup rules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Never

from email_cleanup.aggregate import extract_domain
from email_cleanup.config import CleanupConfig, CleanupRule
from email_cleanup.models import CleanupDecision, InboxMessage
from email_cleanup.safety import evaluate_safety


def is_promotional(message: InboxMessage, config: CleanupConfig) -> bool:
    labels = {label.upper() for label in message.label_ids}
    if labels & config.promotional_labels:
        return True
    if message.list_unsubscribe.strip():
        return True
    domain = extract_domain(message.sender_email)
    if domain in config.newsletter_domains:
        return True
    haystack = f"{message.subject} {message.snippet}".lower()
    return any(keyword in haystack for keyword in config.subject_keywords)


def is_old_unread_marketing(
    message: InboxMessage,
    config: CleanupConfig,
    now: datetime,
    promotional: bool,
) -> bool:
    if not promotional or not message.unread:
        return False
    received = datetime.fromtimestamp(message.internal_date_ms / 1000, tz=timezone.utc)
    age_days = (now - received).total_seconds() / 86400
    return age_days >= config.old_unread_marketing_days


def _rule_matches(
    rule: CleanupRule,
    message: InboxMessage,
    promotional: bool,
    high_volume_sender: bool,
    old_unread_marketing: bool,
    config: CleanupConfig,
) -> bool:
    match rule.match:
        case "high_volume_promotional":
            return promotional and high_volume_sender
        case "old_unread_marketing":
            return old_unread_marketing
        case "blocklist":
            sender = message.sender_email.lower()
            domain = extract_domain(sender)
            return sender in config.blocklist_senders or domain in config.blocklist_senders
        case _:
            exhaustive: Never = rule.match
            raise ValueError(f"Unhandled rule match: {exhaustive}")


def classify_message(
    message: InboxMessage,
    config: CleanupConfig,
    sender_counts: dict[str, int],
    now: datetime,
) -> CleanupDecision:
    promotional = is_promotional(message, config)
    high_volume_sender = (
        sender_counts.get(message.sender_email, 0) >= config.high_volume_min_messages
    )
    old_unread = is_old_unread_marketing(message, config, now, promotional)

    exclusion = evaluate_safety(message)
    if exclusion is not None:
        return CleanupDecision(
            message=message,
            excluded=True,
            exclusion=exclusion,
            candidate=False,
            matched_rule=None,
            action=None,
            promotional=promotional,
            high_volume_sender=high_volume_sender,
            old_unread_marketing=old_unread,
        )

    sender = message.sender_email.lower()
    domain = extract_domain(sender)
    if sender in config.allowlist_senders or domain in config.allowlist_senders:
        return CleanupDecision(
            message=message,
            excluded=True,
            exclusion=None,
            candidate=False,
            matched_rule=None,
            action=None,
            promotional=promotional,
            high_volume_sender=high_volume_sender,
            old_unread_marketing=old_unread,
        )

    for rule in config.rules:
        if _rule_matches(
            rule,
            message,
            promotional,
            high_volume_sender,
            old_unread,
            config,
        ):
            return CleanupDecision(
                message=message,
                excluded=False,
                exclusion=None,
                candidate=True,
                matched_rule=rule.name,
                action=rule.action,
                promotional=promotional,
                high_volume_sender=high_volume_sender,
                old_unread_marketing=old_unread,
            )

    return CleanupDecision(
        message=message,
        excluded=False,
        exclusion=None,
        candidate=False,
        matched_rule=None,
        action=None,
        promotional=promotional,
        high_volume_sender=high_volume_sender,
        old_unread_marketing=old_unread,
    )
