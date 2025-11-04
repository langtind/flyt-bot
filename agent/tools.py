"""Agent tools for expense processing"""
import os
from dotenv import load_dotenv
from langchain.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.types import interrupt
from pydantic import BaseModel, Field
from ExchangeRateApi.client import ExchangeRateApiClient

# Load environment variables
load_dotenv()

# Initialize currency conversion client
_exchange_client = None

def get_exchange_client():
    """Get or create ExchangeRateApiClient singleton"""
    global _exchange_client
    if _exchange_client is None:
        api_key = os.getenv("EXCHANGERATE_API_KEY")
        if not api_key:
            raise ValueError("EXCHANGERATE_API_KEY not set in .env")
        _exchange_client = ExchangeRateApiClient(api_key=api_key)
    return _exchange_client


class ParsedReceipt(BaseModel):
    """Structured receipt data extracted by LLM"""
    merchant: str | None = Field(None, description="Business/merchant name")
    date: str | None = Field(None, description="Transaction date in YYYY-MM-DD format")
    total: float | None = Field(None, description="Total amount as number")
    currency: str | None = Field(None, description="ISO currency code (NOK, EUR, USD, etc.)")


@tool
def parse_receipt(text: str) -> ParsedReceipt:
    """
    Parse receipt text and extract structured data using LLM.

    Uses GPT-4o with structured output to extract:
    - Merchant name
    - Date (YYYY-MM-DD format)
    - Total amount
    - Currency (ISO 4217 code)

    Args:
        text: Raw receipt text

    Returns:
        ParsedReceipt with extracted data (fields may be None if not found)
    """
    llm = ChatOpenAI(
        model="gpt-4o",
        api_key=os.getenv("OPENAI_API_KEY")
    )

    # Use structured output (LangChain 1.0 feature)
    structured_llm = llm.with_structured_output(ParsedReceipt)

    prompt = f"""Extract receipt information from the following text:

{text}

Return structured data with:
- merchant: The business/merchant name (or null if not found)
- date: Transaction date in YYYY-MM-DD format (or null if not found)
- total: The total amount as a number (or null if not found)
- currency: ISO currency code like "NOK", "EUR", "USD" (or null if not found)

If you cannot find a field, return null for that field.
"""

    result = structured_llm.invoke(prompt)
    return result


@tool
def ask_user(question: str, context: str = "") -> str:
    """
    Ask the user for information. Pauses agent execution until user responds.

    This tool triggers Human-in-the-Loop (HIL) interrupt. The agent will pause
    and wait for the user to provide an answer via the API.

    Args:
        question: Clear question to ask the user
        context: Optional context about why you're asking

    Returns:
        User's answer as string
    """
    # LangGraph interrupt - pauses execution and returns control to caller
    # When agent is resumed with Command(resume=<answer>), this returns the answer
    response = interrupt({
        "question": question,
        "context": context
    })

    return response


@tool
def convert_currency(amount: float, from_currency: str, to_currency: str, date: str) -> dict:
    """
    Convert amount between currencies using historical exchange rates.

    Uses historical rates from the specified date to ensure accurate conversion
    for past expenses. Essential for travel expense reports with foreign currency.

    Args:
        amount: Amount to convert
        from_currency: Source currency (ISO 4217 code, e.g., "EUR", "USD")
        to_currency: Target currency (ISO 4217 code, e.g., "NOK")
        date: Date for the exchange rate in YYYY-MM-DD format (use receipt date)

    Returns:
        Dict with original amount, exchange rate, converted amount, and date

    Example:
        >>> convert_currency(23.5, "EUR", "NOK", "2025-01-04")
        {
            "original_amount": 23.5,
            "original_currency": "EUR",
            "converted_amount": 270.25,
            "converted_currency": "NOK",
            "rate": 11.5,
            "rate_date": "2025-01-04"
        }
    """
    client = get_exchange_client()

    # Get historical exchange rate for the specified date
    rates_data = client.historical(date=date, base=from_currency)
    rate = rates_data["rates"].get(to_currency)

    if not rate:
        raise ValueError(f"Exchange rate not available for {to_currency}")

    return {
        "original_amount": amount,
        "original_currency": from_currency,
        "converted_amount": amount * rate,
        "converted_currency": to_currency,
        "rate": rate,
        "rate_date": date
    }


@tool
def generate_report(receipts: list[dict], travel_data: dict, metadata: dict) -> str:
    """
    Generate final expense report in markdown format.

    Args:
        receipts: List of parsed receipts (dict with merchant, date, total, currency)
        travel_data: Travel information (drove_car, km, start_location, end_location)
        metadata: User metadata (navn, sted, etc.)

    Returns:
        Markdown formatted expense report
    """
    # Build markdown report
    md = "# Reiseregning\n\n"

    # Metadata section
    md += "## Reisende\n\n"
    md += f"- **Navn:** {metadata.get('navn', 'N/A')}\n"
    md += f"- **Hjemsted:** {metadata.get('sted', 'N/A')}\n"
    md += "\n"

    # Travel info section (if applicable)
    if travel_data.get("drove_car"):
        md += "## Reiseinformasjon\n\n"
        md += "- **Kjørt bil:** Ja\n"
        md += f"- **Fra:** {travel_data.get('start_location', 'N/A')}\n"
        md += f"- **Til:** {travel_data.get('end_location', 'N/A')}\n"
        md += f"- **Kilometer:** {travel_data.get('km', 'N/A')} km\n"
        md += "\n"

    # Receipts section
    md += "## Utlegg\n\n"
    total_nok = 0.0

    for i, receipt in enumerate(receipts, 1):
        md += f"### Utlegg {i}\n\n"
        md += f"- **Sted:** {receipt.get('merchant', 'N/A')}\n"
        md += f"- **Dato:** {receipt.get('date', 'N/A')}\n"
        md += f"- **Beløp:** {receipt.get('total', 0)} {receipt.get('currency', 'NOK')}\n"

        # Currency conversion - use converted data if provided by agent
        # Agent should use convert_currency tool for non-NOK amounts
        currency = receipt.get('currency', 'NOK')
        amount = receipt.get('total', 0)

        if 'converted_amount' in receipt and 'rate' in receipt:
            # Agent has already converted using convert_currency tool
            amount_nok = receipt['converted_amount']
            rate = receipt['rate']
            md += f"- **I NOK:** {amount_nok:.2f} NOK (kurs: {rate})\n"
            total_nok += amount_nok
        elif currency == 'NOK':
            # Already in NOK
            total_nok += amount
        else:
            # Foreign currency but no conversion provided - use original amount as fallback
            # (Agent should have used convert_currency tool)
            total_nok += amount
            md += f"- **Advarsel:** Valutakonvertering mangler for {currency}\n"

        md += "\n"

    # Total section
    md += "## Total\n\n"
    md += f"**{total_nok:.2f} NOK**\n"

    return md
