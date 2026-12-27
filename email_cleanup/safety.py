"""Hard safety exclusions that always override cleanup rules.

These checks run before any archive, label, or trash action. Config cannot
disable them. Starred and important mail is always preserved.
"""

from __future__ import annotations

import re

from email_cleanup.models import InboxMessage, SafetyExclusion

PROTECTED_LABELS = frozenset({"STARRED", "IMPORTANT"})

# Receipts / purchases from Gmail's own category are treated as protected.
PROTECTED_CATEGORY_LABELS = frozenset({"CATEGORY_PURCHASES"})

_EXCLUSION_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "bills_invoices_receipts",
        (
            r"\bbill(?:ing|s)?\b",
            r"\binvoice\b",
            r"\breceipt\b",
            r"\border confirmation\b",
            r"\bpayment confirmation\b",
            r"\byour order\b",
            r"\bpurchase confirmation\b",
            r"\btransaction\b",
            r"\bamount due\b",
            r"\bstatement ready\b",
        ),
    ),
    (
        "travel",
        (
            r"\be-?ticket\b",
            r"\bboarding pass\b",
            r"\bitinerary\b",
            r"\bflight confirmation\b",
            r"\btravel confirmation\b",
            r"\bbooking confirmation\b",
            r"\breservation confirmation\b",
            r"\bcheck-?in\b",
            r"\bhotel confirmation\b",
        ),
    ),
    (
        "banking_financial",
        (
            r"\bbank(?:ing)?\b",
            r"\bwire transfer\b",
            r"\bdirect deposit\b",
            r"\baccount balance\b",
            r"\boverdraft\b",
            r"\bcredit card\b",
            r"\bpaypal\b",
            r"\bvenmo\b",
            r"\brobinhood\b",
            r"\bcoinbase\b",
            r"\btax document\b",
            r"\b1099\b",
            r"\bw-?2\b",
            r"\bfinancial notice\b",
        ),
    ),
    (
        "medical_legal",
        (
            r"\bmedical\b",
            r"\bprescription\b",
            r"\blab results?\b",
            r"\bappointment reminder\b",
            r"\bhipaa\b",
            r"\bpharmacy\b",
            r"\bclinic\b",
            r"\blegal notice\b",
            r"\bcourt\b",
            r"\battorney\b",
            r"\bsubpoena\b",
            r"\bcontract\b",
        ),
    ),
    (
        "security_account",
        (
            r"\b2fa\b",
            r"\btwo-factor\b",
            r"\bverification code\b",
            r"\bsecurity alert\b",
            r"\bsecurity notice\b",
            r"\bnew sign-?in\b",
            r"\bpassword reset\b",
            r"\bone-time (?:code|password)\b",
            r"\botp\b",
            r"\baccount (?:notice|alert|security)\b",
            r"\bsuspicious (?:activity|sign-?in)\b",
            r"\bconfirm your (?:email|account)\b",
        ),
    ),
)

_COMPILED: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = tuple(
    (reason, tuple(re.compile(pattern, re.IGNORECASE) for pattern in patterns))
    for reason, patterns in _EXCLUSION_PATTERNS
)


def _haystack(message: InboxMessage) -> str:
    return " ".join(
        part for part in (message.sender, message.subject, message.snippet) if part
    )


def evaluate_safety(message: InboxMessage) -> SafetyExclusion | None:
    """Return an exclusion when the message must never be cleaned up."""
    labels = set(message.label_ids)
    if "STARRED" in labels:
        return SafetyExclusion(reason="starred", detail="Message is starred")
    if "IMPORTANT" in labels:
        return SafetyExclusion(reason="important", detail="Message is marked important")
    if labels & PROTECTED_CATEGORY_LABELS:
        return SafetyExclusion(
            reason="bills_invoices_receipts",
            detail="Gmail categorized this message as a purchase/receipt",
        )

    text = _haystack(message)
    for reason, patterns in _COMPILED:
        for pattern in patterns:
            match = pattern.search(text)
            if match:
                return SafetyExclusion(
                    reason=reason,
                    detail=f"Matched protected term '{match.group(0)}'",
                )
    return None
