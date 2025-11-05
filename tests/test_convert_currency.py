import pytest
from unittest.mock import Mock, patch
from agent.tools import convert_currency


@patch('agent.tools.requests.get')
def test_convert_currency_eur_to_nok(mock_get):
    """Test converting EUR to NOK with historical rate"""
    # Mock the Frankfurter API response
    mock_response = Mock()
    mock_response.json.return_value = {
        "date": "2025-01-04",
        "rates": {"NOK": 11.5}
    }
    mock_response.raise_for_status = Mock()
    mock_get.return_value = mock_response

    # Convert 23.5 EUR to NOK
    result = convert_currency.invoke({
        "amount": 23.5,
        "from_currency": "EUR",
        "to_currency": "NOK",
        "date": "2025-01-04"
    })

    # Verify result
    assert result["original_amount"] == 23.5
    assert result["original_currency"] == "EUR"
    assert result["converted_amount"] == 270.25
    assert result["converted_currency"] == "NOK"
    assert result["rate"] == 11.5
    assert result["rate_date"] == "2025-01-04"

    # Verify API was called correctly
    mock_get.assert_called_once_with(
        "https://api.frankfurter.app/2025-01-04",
        params={"from": "EUR", "to": "NOK"},
        timeout=30
    )


@patch('agent.tools.requests.get')
def test_convert_currency_usd_to_nok(mock_get):
    """Test converting USD to NOK with historical rate"""
    mock_response = Mock()
    mock_response.json.return_value = {
        "date": "2024-12-01",
        "rates": {"NOK": 10.5}
    }
    mock_response.raise_for_status = Mock()
    mock_get.return_value = mock_response

    result = convert_currency.invoke({
        "amount": 100.0,
        "from_currency": "USD",
        "to_currency": "NOK",
        "date": "2024-12-01"
    })

    assert result["original_amount"] == 100.0
    assert result["converted_amount"] == 1050.0
    assert result["rate"] == 10.5


@patch('agent.tools.requests.get')
def test_convert_currency_missing_rate(mock_get):
    """Test error handling when exchange rate is not available"""
    mock_response = Mock()
    mock_response.json.return_value = {
        "date": "2025-01-04",
        "rates": {}  # No NOK rate
    }
    mock_response.raise_for_status = Mock()
    mock_get.return_value = mock_response

    with pytest.raises(ValueError, match="Exchange rate not available"):
        convert_currency.invoke({
            "amount": 50.0,
            "from_currency": "EUR",
            "to_currency": "NOK",
            "date": "2025-01-04"
        })
