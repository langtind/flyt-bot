import pytest
from agent.tools import parse_receipt


def test_parse_receipt_with_full_data():
    """Test parsing receipt with all fields present"""
    text = """
    Receipt from: Test Restaurant
    Date: 2025-01-04
    Total: 150.00 NOK
    """

    result = parse_receipt.invoke(text)

    # Should extract all fields
    assert result.merchant is not None
    assert "test" in result.merchant.lower() or "restaurant" in result.merchant.lower()
    assert result.date == "2025-01-04"
    assert result.total == 150.0
    assert result.currency == "NOK"


def test_parse_receipt_missing_date():
    """Test parsing receipt with missing date"""
    text = "Merchant: Cafe Milano\nTotal: 50.00 EUR"

    result = parse_receipt.invoke(text)

    # Should extract what's available
    assert result.merchant is not None
    assert "cafe" in result.merchant.lower() or "milano" in result.merchant.lower()
    assert result.total == 50.0
    assert result.currency == "EUR"
    assert result.date is None  # Missing!


def test_parse_receipt_empty_text():
    """Test parsing empty receipt text"""
    text = ""

    result = parse_receipt.invoke(text)

    # Should handle gracefully
    assert isinstance(result.merchant, (str, type(None)))
    assert isinstance(result.date, (str, type(None)))
