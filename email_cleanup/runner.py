"""Scan, classify, optionally apply cleanup actions, and emit a report."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from email_cleanup.aggregate import aggregate_senders, count_messages_by_sender
from email_cleanup.classify import classify_message
from email_cleanup.config import CleanupConfig
from email_cleanup.gmail_client import MailboxClient
from email_cleanup.models import CleanupDecision, CleanupReport, SenderStats
from email_cleanup.report import render_markdown, write_github_step_summary, write_report


def _high_volume_promotional_senders(
    sender_stats: list[SenderStats],
    min_messages: int,
) -> list[SenderStats]:
    return [
        stats
        for stats in sender_stats
        if stats.message_count >= min_messages and stats.promotional_count > 0
    ]


def run_cleanup(
    client: MailboxClient,
    config: CleanupConfig,
    *,
    dry_run: bool = True,
    now: datetime | None = None,
    report_path: Path | None = None,
) -> tuple[CleanupReport, str]:
    current_time = now or datetime.now(timezone.utc)
    messages = client.list_inbox_messages(
        query=config.query,
        max_messages=config.max_messages,
        page_size=config.page_size,
    )
    sender_counts = count_messages_by_sender(messages)
    decisions: list[CleanupDecision] = [
        classify_message(message, config, sender_counts, current_time)
        for message in messages
    ]

    applied = 0
    skipped_apply = 0
    errors: list[str] = []
    action_counts: Counter[str] = Counter()

    for decision in decisions:
        if not decision.candidate or decision.action is None:
            continue
        action_counts[decision.action] += 1
        if dry_run:
            skipped_apply += 1
            continue
        try:
            client.apply_action(
                decision.message.id,
                decision.action,
                config.label_name,
            )
            applied += 1
        except Exception as exc:  # noqa: BLE001 — surface apply failures in the report
            errors.append(f"{decision.message.id}: {exc}")

    sender_stats = aggregate_senders(messages, decisions)
    exclusion_counts: Counter[str] = Counter()
    for decision in decisions:
        if decision.exclusion is not None:
            exclusion_counts[decision.exclusion.reason] += 1
        elif decision.excluded:
            exclusion_counts["allowlist"] += 1

    report = CleanupReport(
        dry_run=dry_run,
        scanned=len(messages),
        promotional=sum(1 for item in decisions if item.promotional),
        excluded=sum(1 for item in decisions if item.excluded),
        candidates=sum(1 for item in decisions if item.candidate),
        applied=applied,
        skipped_apply=skipped_apply,
        high_volume_senders=_high_volume_promotional_senders(
            sender_stats, config.high_volume_min_messages
        ),
        sender_stats=sender_stats,
        decisions=decisions,
        exclusion_counts=dict(exclusion_counts),
        action_counts=dict(action_counts),
        errors=errors,
        generated_at=current_time.strftime("%Y-%m-%d %H:%M:%SZ"),
        query=config.query,
    )
    markdown = render_markdown(report)
    if report_path is not None:
        write_report(markdown, report_path)
    write_github_step_summary(markdown)
    return report, markdown
