import pytest
from agent.tools import generate_report


def test_generate_report_basic():
    """Test report generation with single receipt"""
    receipts = [{
        "merchant": "Test Cafe",
        "date": "2025-01-04",
        "total": 150.0,
        "currency": "NOK"
    }]

    travel_data = {"destination": "Oslo", "purpose": "Kundemøte"}
    metadata = {"navn": "Test User"}

    result = generate_report.invoke({
        "receipts": receipts,
        "travel_data": travel_data,
        "metadata": metadata
    })

    # Should contain key elements
    assert "# Reiseregning" in result
    assert "Test User" in result
    assert "Oslo" in result
    assert "Test Cafe" in result
    assert "2025-01-04" in result
    assert "150" in result


def test_generate_report_with_travel():
    """Test report generation with car travel"""
    receipts = [{
        "merchant": "Hotel",
        "date": "2025-01-04",
        "total": 1200.0,
        "currency": "NOK"
    }]

    travel_data = {
        "drove_car": True,
        "km": 250.0,
        "start_location": "Oslo",
        "end_location": "Bergen"
    }

    metadata = {"navn": "Arild", "sted": "Oslo"}

    result = generate_report.invoke({
        "receipts": receipts,
        "travel_data": travel_data,
        "metadata": metadata
    })

    # Should contain travel info
    assert "250" in result
    assert "Bergen" in result or "Oslo" in result


def test_generate_report_currency_conversion():
    """Test report with EUR conversion"""
    receipts = [{
        "merchant": "Lunch Milano",
        "date": "2025-01-04",
        "total": 23.5,
        "currency": "EUR"
    }]

    travel_data = {}
    metadata = {"navn": "Test", "sted": "Oslo"}

    result = generate_report.invoke({
        "receipts": receipts,
        "travel_data": travel_data,
        "metadata": metadata
    })

    # Should show both EUR and NOK
    assert "EUR" in result
    assert "NOK" in result
