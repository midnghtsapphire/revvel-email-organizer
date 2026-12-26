"""Shared data models for the email cleanup agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

CleanupAction = Literal["archive", "label", "trash"]
RuleMatch = Literal["high_volume_promotional", "old_unread_marketing", "blocklist"]


@dataclass(frozen=True)
class InboxMessage:
    id: str
    thread_id: str
    sender: str
    sender_email: str
    subject: str
    snippet: str
    label_ids: tuple[str, ...]
    internal_date_ms: int
    list_unsubscribe: str = ""

    @property
    def unread(self) -> bool:
        return "UNREAD" in self.label_ids

    @property
    def starred(self) -> bool:
        return "STARRED" in self.label_ids

    @property
    def important(self) -> bool:
        return "IMPORTANT" in self.label_ids


@dataclass(frozen=True)
class SafetyExclusion:
    reason: str
    detail: str


@dataclass(frozen=True)
class CleanupDecision:
    message: InboxMessage
    excluded: bool
    exclusion: SafetyExclusion | None
    candidate: bool
    matched_rule: str | None
    action: CleanupAction | None
    promotional: bool
    high_volume_sender: bool
    old_unread_marketing: bool


@dataclass
class SenderStats:
    sender_email: str
    display_name: str
    message_count: int = 0
    unread_count: int = 0
    promotional_count: int = 0
    excluded_count: int = 0
    candidate_count: int = 0
    subjects: list[str] = field(default_factory=list)


@dataclass
class CleanupReport:
    dry_run: bool
    scanned: int
    promotional: int
    excluded: int
    candidates: int
    applied: int
    skipped_apply: int
    high_volume_senders: list[SenderStats]
    sender_stats: list[SenderStats]
    decisions: list[CleanupDecision]
    exclusion_counts: dict[str, int]
    action_counts: dict[str, int]
    errors: list[str]
    generated_at: str
    query: str
