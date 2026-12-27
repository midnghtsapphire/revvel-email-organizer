"""Load and validate cleanup_rules.yaml."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from email_cleanup.models import CleanupAction, RuleMatch

ALLOWED_ACTIONS: frozenset[str] = frozenset({"archive", "label", "trash"})
ALLOWED_MATCHES: frozenset[str] = frozenset(
    {"high_volume_promotional", "old_unread_marketing", "blocklist"}
)

DEFAULT_CONFIG_PATH = Path("config/cleanup_rules.yaml")


class ConfigError(ValueError):
    """Raised when the cleanup rules file is missing or invalid."""


@dataclass(frozen=True)
class CleanupRule:
    name: str
    match: RuleMatch
    action: CleanupAction


@dataclass(frozen=True)
class CleanupConfig:
    query: str
    max_messages: int
    page_size: int
    high_volume_min_messages: int
    old_unread_marketing_days: int
    default_action: CleanupAction
    label_name: str
    allowlist_senders: frozenset[str]
    blocklist_senders: frozenset[str]
    promotional_labels: frozenset[str]
    newsletter_domains: frozenset[str]
    subject_keywords: tuple[str, ...]
    rules: tuple[CleanupRule, ...]


def _as_str_list(value: Any, field_name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"{field_name} must be a list of strings")
    return [item.strip() for item in value if item.strip()]


def _require_mapping(value: Any, field_name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{field_name} must be a mapping")
    return value


def _normalize_sender(value: str) -> str:
    return value.strip().lower()


def _parse_action(value: Any, field_name: str) -> CleanupAction:
    if not isinstance(value, str) or value not in ALLOWED_ACTIONS:
        raise ConfigError(
            f"{field_name} must be one of: {', '.join(sorted(ALLOWED_ACTIONS))}"
        )
    return value  # type: ignore[return-value]


def load_config(path: Path | str | None = None) -> CleanupConfig:
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not config_path.is_file():
        raise ConfigError(f"Cleanup config not found: {config_path}")

    with config_path.open(encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    if not isinstance(raw, dict):
        raise ConfigError("Cleanup config root must be a mapping")

    scan = _require_mapping(raw.get("scan", {}), "scan")
    thresholds = _require_mapping(raw.get("thresholds", {}), "thresholds")
    apply = _require_mapping(raw.get("apply", {}), "apply")
    promotional = _require_mapping(raw.get("promotional", {}), "promotional")

    query = str(scan.get("query", "in:inbox")).strip() or "in:inbox"
    max_messages = int(scan.get("max_messages", 300))
    page_size = int(scan.get("page_size", 100))
    if max_messages < 1:
        raise ConfigError("scan.max_messages must be >= 1")
    if page_size < 1 or page_size > 500:
        raise ConfigError("scan.page_size must be between 1 and 500")

    high_volume_min = int(thresholds.get("high_volume_min_messages", 5))
    old_unread_days = int(thresholds.get("old_unread_marketing_days", 30))
    if high_volume_min < 1:
        raise ConfigError("thresholds.high_volume_min_messages must be >= 1")
    if old_unread_days < 1:
        raise ConfigError("thresholds.old_unread_marketing_days must be >= 1")

    default_action = _parse_action(apply.get("default_action", "archive"), "apply.default_action")
    label_name = str(apply.get("label_name", "Revvel/Cleanup")).strip() or "Revvel/Cleanup"

    allowlist = frozenset(
        _normalize_sender(item) for item in _as_str_list(raw.get("allowlist_senders"), "allowlist_senders")
    )
    blocklist = frozenset(
        _normalize_sender(item) for item in _as_str_list(raw.get("blocklist_senders"), "blocklist_senders")
    )

    promotional_labels = frozenset(
        item.strip().upper()
        for item in _as_str_list(promotional.get("gmail_labels"), "promotional.gmail_labels")
    )
    newsletter_domains = frozenset(
        item.strip().lower()
        for item in _as_str_list(promotional.get("newsletter_domains"), "promotional.newsletter_domains")
    )
    subject_keywords = tuple(
        item.strip().lower()
        for item in _as_str_list(promotional.get("subject_keywords"), "promotional.subject_keywords")
    )

    raw_rules = raw.get("rules", [])
    if not isinstance(raw_rules, list) or not raw_rules:
        raise ConfigError("rules must be a non-empty list")

    rules: list[CleanupRule] = []
    for index, item in enumerate(raw_rules):
        mapping = _require_mapping(item, f"rules[{index}]")
        name = str(mapping.get("name", "")).strip()
        match = str(mapping.get("match", "")).strip()
        if not name:
            raise ConfigError(f"rules[{index}].name is required")
        if match not in ALLOWED_MATCHES:
            raise ConfigError(
                f"rules[{index}].match must be one of: {', '.join(sorted(ALLOWED_MATCHES))}"
            )
        action = _parse_action(mapping.get("action", default_action), f"rules[{index}].action")
        rules.append(CleanupRule(name=name, match=match, action=action))  # type: ignore[arg-type]

    return CleanupConfig(
        query=query,
        max_messages=max_messages,
        page_size=page_size,
        high_volume_min_messages=high_volume_min,
        old_unread_marketing_days=old_unread_days,
        default_action=default_action,
        label_name=label_name,
        allowlist_senders=allowlist,
        blocklist_senders=blocklist,
        promotional_labels=promotional_labels,
        newsletter_domains=newsletter_domains,
        subject_keywords=subject_keywords,
        rules=tuple(rules),
    )
