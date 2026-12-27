"""Sender aggregation and promotional classification tests."""

from __future__ import annotations

from email_cleanup.aggregate import (
    aggregate_senders,
    count_messages_by_sender,
    extract_display_name,
    extract_email_address,
)
from email_cleanup.classify import classify_message, is_promotional
from tests.conftest import FIXED_NOW, make_message


def test_extract_email_address_from_display_header() -> None:
    assert extract_email_address('Weekly Deals <News@Shop.TEST>') == "news@shop.test"
    assert extract_email_address("plain@example.com") == "plain@example.com"
    assert extract_display_name('Weekly Deals <news@shop.test>') == "Weekly Deals"


def test_count_and_aggregate_senders() -> None:
    messages = [
        make_message(message_id="1", sender_email="a@promo.test", subject="Sale 1"),
        make_message(message_id="2", sender_email="a@promo.test", subject="Sale 2", unread=True),
        make_message(message_id="3", sender_email="b@other.test", subject="Hello"),
        make_message(message_id="4", sender_email="a@promo.test", subject="Sale 3"),
    ]
    counts = count_messages_by_sender(messages)
    assert counts == {"a@promo.test": 3, "b@other.test": 1}

    stats = aggregate_senders(messages)
    assert [item.sender_email for item in stats] == ["a@promo.test", "b@other.test"]
    assert stats[0].message_count == 3
    assert stats[0].unread_count == 1
    assert stats[0].subjects == ["Sale 1", "Sale 2", "Sale 3"]


def test_high_volume_promotional_sender_becomes_candidate(sample_config) -> None:
    messages = [
        make_message(
            message_id=str(index),
            sender_email="blast@shop.test",
            subject=f"Sale {index}",
            labels=("INBOX", "CATEGORY_PROMOTIONS"),
        )
        for index in range(3)
    ]
    counts = count_messages_by_sender(messages)
    decisions = [
        classify_message(message, sample_config, counts, FIXED_NOW) for message in messages
    ]
    assert all(decision.candidate for decision in decisions)
    assert all(decision.matched_rule == "high_volume_promotional" for decision in decisions)
    assert all(decision.action == "archive" for decision in decisions)

    stats = aggregate_senders(messages, decisions)
    assert stats[0].promotional_count == 3
    assert stats[0].candidate_count == 3


def test_low_volume_sender_is_not_cleaned_unless_old_unread(sample_config) -> None:
    message = make_message(
        message_id="solo",
        sender_email="once@shop.test",
        subject="Weekend sale",
        labels=("INBOX", "CATEGORY_PROMOTIONS"),
        unread=False,
        age_days=2,
    )
    decision = classify_message(message, sample_config, {"once@shop.test": 1}, FIXED_NOW)
    assert decision.promotional is True
    assert decision.high_volume_sender is False
    assert decision.candidate is False


def test_old_unread_marketing_is_candidate_even_if_low_volume(sample_config) -> None:
    message = make_message(
        message_id="old-1",
        sender_email="digest@substack.com",
        subject="Newsletter issue 9",
        labels=("INBOX", "CATEGORY_UPDATES"),
        unread=True,
        age_days=45,
        list_unsubscribe="<mailto:leave@substack.com>",
    )
    decision = classify_message(
        message, sample_config, {"digest@substack.com": 1}, FIXED_NOW
    )
    assert decision.old_unread_marketing is True
    assert decision.candidate is True
    assert decision.matched_rule == "old_unread_marketing"


def test_is_promotional_detects_newsletter_domain_and_keywords(sample_config) -> None:
    newsletter = make_message(
        message_id="n1",
        sender_email="author@substack.com",
        subject="Hello",
    )
    keyword = make_message(
        message_id="n2",
        sender_email="hello@example.com",
        subject="Please unsubscribe me?",
    )
    ordinary = make_message(
        message_id="n3",
        sender_email="friend@example.com",
        subject="Dinner on Sunday?",
    )
    assert is_promotional(newsletter, sample_config) is True
    assert is_promotional(keyword, sample_config) is True
    assert is_promotional(ordinary, sample_config) is False
