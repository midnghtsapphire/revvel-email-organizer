"""Resolve Gmail OAuth credentials from environment variables.

Preferred names match the task contract (GMAIL_*). Existing Revvel
convention (GOOGLE_*) is accepted as a fallback so one Google Cloud
client can serve both the app and the scheduled cleanup job.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


class CredentialError(RuntimeError):
    """Raised when required Gmail OAuth environment variables are missing."""


def _first_env(*names: str) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


@dataclass(frozen=True)
class GmailCredentials:
    client_id: str
    client_secret: str
    refresh_token: str
    client_id_source: str
    client_secret_source: str
    refresh_token_source: str


def _source_for(*names: str) -> str:
    for name in names:
        if os.environ.get(name, "").strip():
            return name
    return names[0]


def load_credentials() -> GmailCredentials:
    client_id_names = ("GMAIL_CLIENT_ID", "GOOGLE_CLIENT_ID")
    client_secret_names = ("GMAIL_CLIENT_SECRET", "GOOGLE_CLIENT_SECRET")
    refresh_token_names = ("GMAIL_REFRESH_TOKEN", "GOOGLE_REFRESH_TOKEN")

    client_id = _first_env(*client_id_names)
    client_secret = _first_env(*client_secret_names)
    refresh_token = _first_env(*refresh_token_names)

    missing: list[str] = []
    if not client_id:
        missing.append("GMAIL_CLIENT_ID (or GOOGLE_CLIENT_ID)")
    if not client_secret:
        missing.append("GMAIL_CLIENT_SECRET (or GOOGLE_CLIENT_SECRET)")
    if not refresh_token:
        missing.append("GMAIL_REFRESH_TOKEN (or GOOGLE_REFRESH_TOKEN)")
    if missing:
        raise CredentialError(
            "Missing Gmail OAuth credentials: " + ", ".join(missing)
        )

    return GmailCredentials(
        client_id=client_id,
        client_secret=client_secret,
        refresh_token=refresh_token,
        client_id_source=_source_for(*client_id_names),
        client_secret_source=_source_for(*client_secret_names),
        refresh_token_source=_source_for(*refresh_token_names),
    )


def parse_dry_run(raw: str | None, default: bool = True) -> bool:
    """Dry-run is the default. Only explicit false-like values enable apply mode."""
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized == "":
        return default
    if normalized in {"0", "false", "no", "off"}:
        return False
    return True
