"""Safety exclusion tests — protected mail must never be cleaned up."""

from __future__ import annotations

import pytest

from email_cleanup.classify import classify_message
from email_cleanup.safety import evaluate_safety
from tests.conftest import FIXED_NOW, make_message


@pytest.mark.parametrize(
    ("subject", "snippet", "labels", "reason"),
    [
        ("Your invoice is ready", "", ("INBOX",), "bills_invoices_receipts"),
        ("Payment receipt for order 123", "", ("INBOX",), "bills_invoices_receipts"),
        ("Your bill is due", "Amount due Friday", ("INBOX",), "bills_invoices_receipts"),
        ("Flight confirmation ABC123", "", ("INBOX",), "travel"),
        ("Your e-ticket is attached", "", ("INBOX",), "travel"),
        ("Boarding pass for UA 441", "", ("INBOX",), "travel"),
        ("Bank statement available", "", ("INBOX",), "banking_financial"),
        ("Credit card payment posted", "", ("INBOX",), "banking_financial"),
        ("Lab results from your clinic", "", ("INBOX",), "medical_legal"),
        ("Legal notice regarding your contract", "", ("INBOX",), "medical_legal"),
        ("Your verification code is 123456", "", ("INBOX",), "security_account"),
        ("Security alert: new sign-in", "", ("INBOX",), "security_account"),
        ("Password reset requested", "", ("INBOX",), "security_account"),
        ("Weekly deals", "unsubscribe here", ("INBOX", "STARRED"), "starred"),
        ("Weekly deals", "unsubscribe here", ("INBOX", "IMPORTANT"), "important"),
        ("Thanks for shopping", "", ("INBOX", "CATEGORY_PURCHASES"), "bills_invoices_receipts"),
    ],
)
def test_evaluate_safety_excludes_protected_mail(
    subject: str, snippet: str, labels: tuple[str, ...], reason: str
) -> None:
    message = make_message(
        message_id="m1",
        sender_email="news@promo.test",
        subject=subject,
        snippet=snippet,
        labels=labels,
        unread=True,
        age_days=90,
        list_unsubscribe="<mailto:unsub@promo.test>",
    )
    exclusion = evaluate_safety(message)
    assert exclusion is not None
    assert exclusion.reason == reason


def test_promotional_mail_without_protected_terms_is_not_excluded() -> None:
    message = make_message(
        message_id="m2",
        sender_email="deals@shop.test",
        subject="Weekend sale starts now",
        snippet="Unsubscribe anytime",
        labels=("INBOX", "CATEGORY_PROMOTIONS", "UNREAD"),
    )
    assert evaluate_safety(message) is None


def test_safety_exclusion_blocks_cleanup_even_when_rules_match(sample_config) -> None:
    message = make_message(
        message_id="invoice-1",
        sender_email="deals@shop.test",
        subject="Your invoice and weekend sale",
        snippet="Unsubscribe",
        labels=("INBOX", "CATEGORY_PROMOTIONS", "UNREAD"),
        age_days=90,
        list_unsubscribe="<mailto:unsub@shop.test>",
    )
    sender_counts = {"deals@shop.test": 10}
    decision = classify_message(message, sample_config, sender_counts, FIXED_NOW)
    assert decision.excluded is True
    assert decision.candidate is False
    assert decision.action is None
    assert decision.exclusion is not None
    assert decision.exclusion.reason == "bills_invoices_receipts"


def test_starred_promotional_mail_is_never_a_candidate(sample_config) -> None:
    message = make_message(
        message_id="star-1",
        sender_email="news@substack.com",
        subject="Newsletter issue 12",
        labels=("INBOX", "STARRED", "CATEGORY_UPDATES"),
        unread=True,
        age_days=60,
    )
    decision = classify_message(
        message, sample_config, {"news@substack.com": 8}, FIXED_NOW
    )
    assert decision.excluded is True
    assert decision.candidate is False
    assert decision.exclusion is not None
    assert decision.exclusion.reason == "starred"
