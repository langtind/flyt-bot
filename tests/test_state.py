import pytest
from agent.state import Receipt


def test_receipt_creation_with_all_fields():
    receipt = Receipt(
        merchant="Test Cafe",
        date="2025-01-04",
        total=150.0,
        currency="NOK",
        confidence=0.95
    )

    assert receipt.merchant == "Test Cafe"
    assert receipt.date == "2025-01-04"
    assert receipt.total == 150.0
    assert receipt.currency == "NOK"
    assert receipt.confidence == 0.95


def test_receipt_creation_with_defaults():
    receipt = Receipt()

    assert receipt.merchant is None
    assert receipt.date is None
    assert receipt.total is None
    assert receipt.currency is None
    assert receipt.confidence == 0.0
