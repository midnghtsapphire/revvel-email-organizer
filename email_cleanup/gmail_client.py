"""Minimal Gmail REST client using OAuth2 refresh tokens.

Uses the Gmail API over HTTPS with the Python standard library.
Permanent delete endpoints are intentionally not implemented.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Never, Protocol

from email_cleanup.aggregate import extract_email_address
from email_cleanup.credentials import GmailCredentials
from email_cleanup.models import CleanupAction, InboxMessage

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_URL = "https://gmail.googleapis.com/gmail/v1"
METADATA_HEADERS = ("From", "Subject", "Date", "List-Unsubscribe")


class GmailClientError(RuntimeError):
    """Raised when Gmail or Google OAuth requests fail."""


class MailboxClient(Protocol):
    def list_inbox_messages(
        self, query: str, max_messages: int, page_size: int
    ) -> list[InboxMessage]:
        ...

    def apply_action(
        self, message_id: str, action: CleanupAction, label_name: str
    ) -> None:
        ...


def _request_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    form: dict[str, str] | None = None,
) -> dict[str, Any]:
    data: bytes | None = None
    request_headers = dict(headers or {})
    if form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        request_headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        request_headers["Content-Type"] = "application/json"

    request = urllib.request.Request(url, data=data, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read().decode("utf-8")
            if not payload:
                return {}
            parsed = json.loads(payload)
            if not isinstance(parsed, dict):
                raise GmailClientError("Unexpected non-object JSON response")
            return parsed
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise GmailClientError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise GmailClientError(f"Network error calling {url}: {exc.reason}") from exc


def refresh_access_token(credentials: GmailCredentials) -> str:
    payload = _request_json(
        "POST",
        GOOGLE_TOKEN_URL,
        form={
            "client_id": credentials.client_id,
            "client_secret": credentials.client_secret,
            "refresh_token": credentials.refresh_token,
            "grant_type": "refresh_token",
        },
    )
    token = str(payload.get("access_token", "")).strip()
    if not token:
        raise GmailClientError("Google token response did not include an access_token")
    return token


def _header_map(payload: dict[str, Any]) -> dict[str, str]:
    headers = payload.get("headers") or []
    result: dict[str, str] = {}
    if not isinstance(headers, list):
        return result
    for item in headers:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if name:
            result[name.lower()] = str(item.get("value", ""))
    return result


def parse_gmail_message(raw: dict[str, Any]) -> InboxMessage:
    payload = raw.get("payload") if isinstance(raw.get("payload"), dict) else {}
    headers = _header_map(payload if isinstance(payload, dict) else {})
    sender = headers.get("from", "")
    label_ids = raw.get("labelIds") or []
    if not isinstance(label_ids, list):
        label_ids = []
    internal_date = raw.get("internalDate") or "0"
    try:
        internal_date_ms = int(internal_date)
    except (TypeError, ValueError):
        internal_date_ms = 0
    return InboxMessage(
        id=str(raw.get("id", "")),
        thread_id=str(raw.get("threadId", "")),
        sender=sender,
        sender_email=extract_email_address(sender),
        subject=headers.get("subject", ""),
        snippet=str(raw.get("snippet", "")),
        label_ids=tuple(str(label) for label in label_ids),
        internal_date_ms=internal_date_ms,
        list_unsubscribe=headers.get("list-unsubscribe", ""),
    )


class GmailClient:
    """Authenticated Gmail client for scan + non-destructive cleanup actions."""

    def __init__(self, access_token: str) -> None:
        self._access_token = access_token
        self._label_ids: dict[str, str] = {}

    @classmethod
    def from_credentials(cls, credentials: GmailCredentials) -> GmailClient:
        return cls(refresh_access_token(credentials))

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._access_token}"}

    def list_inbox_messages(
        self, query: str, max_messages: int, page_size: int
    ) -> list[InboxMessage]:
        collected: list[InboxMessage] = []
        page_token: str | None = None
        while len(collected) < max_messages:
            remaining = max_messages - len(collected)
            params = {
                "q": query,
                "maxResults": str(min(page_size, remaining)),
            }
            if page_token:
                params["pageToken"] = page_token
            url = f"{GMAIL_API_URL}/users/me/messages?{urllib.parse.urlencode(params)}"
            listing = _request_json("GET", url, headers=self._headers())
            stubs = listing.get("messages") or []
            if not isinstance(stubs, list) or not stubs:
                break
            for stub in stubs:
                if not isinstance(stub, dict) or not stub.get("id"):
                    continue
                collected.append(self.get_message(str(stub["id"])))
                if len(collected) >= max_messages:
                    break
            next_token = listing.get("nextPageToken")
            page_token = str(next_token) if next_token else None
            if not page_token:
                break
        return collected

    def get_message(self, message_id: str) -> InboxMessage:
        params = [("format", "metadata")]
        for header in METADATA_HEADERS:
            params.append(("metadataHeaders", header))
        url = (
            f"{GMAIL_API_URL}/users/me/messages/{urllib.parse.quote(message_id)}"
            f"?{urllib.parse.urlencode(params)}"
        )
        raw = _request_json("GET", url, headers=self._headers())
        return parse_gmail_message(raw)

    def _list_labels(self) -> list[dict[str, Any]]:
        payload = _request_json(
            "GET",
            f"{GMAIL_API_URL}/users/me/labels",
            headers=self._headers(),
        )
        labels = payload.get("labels") or []
        return labels if isinstance(labels, list) else []

    def get_or_create_label(self, name: str) -> str:
        cached = self._label_ids.get(name.lower())
        if cached:
            return cached
        for label in self._list_labels():
            if not isinstance(label, dict):
                continue
            label_name = str(label.get("name", ""))
            label_id = str(label.get("id", ""))
            if label_name:
                self._label_ids[label_name.lower()] = label_id
            if label_name.lower() == name.lower() and label_id:
                return label_id
        created = _request_json(
            "POST",
            f"{GMAIL_API_URL}/users/me/labels",
            headers=self._headers(),
            body={
                "name": name,
                "labelListVisibility": "labelShow",
                "messageListVisibility": "show",
            },
        )
        label_id = str(created.get("id", "")).strip()
        if not label_id:
            raise GmailClientError(f"Failed to create Gmail label '{name}'")
        self._label_ids[name.lower()] = label_id
        return label_id

    def modify_labels(
        self,
        message_id: str,
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None:
        url = (
            f"{GMAIL_API_URL}/users/me/messages/"
            f"{urllib.parse.quote(message_id)}/modify"
        )
        _request_json(
            "POST",
            url,
            headers=self._headers(),
            body={"addLabelIds": add_label_ids, "removeLabelIds": remove_label_ids},
        )

    def trash_message(self, message_id: str) -> None:
        url = (
            f"{GMAIL_API_URL}/users/me/messages/"
            f"{urllib.parse.quote(message_id)}/trash"
        )
        _request_json("POST", url, headers=self._headers(), body={})

    def apply_action(
        self, message_id: str, action: CleanupAction, label_name: str
    ) -> None:
        match action:
            case "archive":
                label_id = self.get_or_create_label(label_name)
                self.modify_labels(message_id, [label_id], ["INBOX"])
            case "label":
                label_id = self.get_or_create_label(label_name)
                self.modify_labels(message_id, [label_id], [])
            case "trash":
                self.trash_message(message_id)
            case _:
                exhaustive: Never = action
                raise GmailClientError(f"Refusing unknown cleanup action: {exhaustive}")
