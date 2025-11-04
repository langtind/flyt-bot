import pytest
from unittest.mock import Mock, patch
from agent.tools import convert_currency


@patch('agent.tools.get_exchange_client')
def test_convert_currency_eur_to_nok(mock_get_client):
    """Test converting EUR to NOK with historical rate"""
    # Mock the ExchangeRateApiClient
    mock_client = Mock()
    mock_client.historical.return_value = {
        "rates": {"NOK": 11.5}
    }
    mock_get_client.return_value = mock_client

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
    mock_client.historical.assert_called_once_with(
        date="2025-01-04",
        base="EUR"
    )


@patch('agent.tools.get_exchange_client')
def test_convert_currency_usd_to_nok(mock_get_client):
    """Test converting USD to NOK with historical rate"""
    mock_client = Mock()
    mock_client.historical.return_value = {
        "rates": {"NOK": 10.5}
    }
    mock_get_client.return_value = mock_client

    result = convert_currency.invoke({
        "amount": 100.0,
        "from_currency": "USD",
        "to_currency": "NOK",
        "date": "2024-12-01"
    })

    assert result["original_amount"] == 100.0
    assert result["converted_amount"] == 1050.0
    assert result["rate"] == 10.5


@patch('agent.tools.get_exchange_client')
def test_convert_currency_missing_rate(mock_get_client):
    """Test error handling when exchange rate is not available"""
    mock_client = Mock()
    mock_client.historical.return_value = {
        "rates": {}  # No NOK rate
    }
    mock_get_client.return_value = mock_client

    with pytest.raises(ValueError, match="Exchange rate not available"):
        convert_currency.invoke({
            "amount": 50.0,
            "from_currency": "EUR",
            "to_currency": "NOK",
            "date": "2025-01-04"
        })
