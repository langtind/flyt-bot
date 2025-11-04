"""Agent tools for expense processing"""
import os
from dotenv import load_dotenv
from langchain.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

# Load environment variables
load_dotenv()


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
