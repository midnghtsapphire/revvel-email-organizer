"""Sender aggregation helpers."""

from __future__ import annotations

from collections import defaultdict

from email_cleanup.models import CleanupDecision, InboxMessage, SenderStats


def extract_email_address(from_header: str) -> str:
    value = from_header.strip()
    if "<" in value and ">" in value:
        start = value.rfind("<") + 1
        end = value.rfind(">")
        value = value[start:end]
    return value.strip().lower()


def extract_display_name(from_header: str) -> str:
    value = from_header.strip()
    if "<" in value:
        name = value[: value.rfind("<")].strip().strip('"')
        if name:
            return name
    return extract_email_address(from_header)


def extract_domain(email_address: str) -> str:
    if "@" not in email_address:
        return ""
    return email_address.rsplit("@", 1)[-1].lower()


def count_messages_by_sender(messages: list[InboxMessage]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for message in messages:
        counts[message.sender_email] += 1
    return dict(counts)


def aggregate_senders(
    messages: list[InboxMessage],
    decisions: list[CleanupDecision] | None = None,
) -> list[SenderStats]:
    by_sender: dict[str, SenderStats] = {}
    decision_by_id = {item.message.id: item for item in decisions or []}

    for message in messages:
        stats = by_sender.get(message.sender_email)
        if stats is None:
            stats = SenderStats(
                sender_email=message.sender_email,
                display_name=extract_display_name(message.sender),
            )
            by_sender[message.sender_email] = stats
        stats.message_count += 1
        if message.unread:
            stats.unread_count += 1
        if len(stats.subjects) < 3 and message.subject:
            stats.subjects.append(message.subject)

        decision = decision_by_id.get(message.id)
        if decision is None:
            continue
        if decision.promotional:
            stats.promotional_count += 1
        if decision.excluded:
            stats.excluded_count += 1
        if decision.candidate:
            stats.candidate_count += 1

    ranked = sorted(
        by_sender.values(),
        key=lambda item: (-item.message_count, item.sender_email),
    )
    return ranked
