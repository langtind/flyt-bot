"""Agent tools for expense processing"""

import os
import base64
import requests
from io import BytesIO
from dotenv import load_dotenv
from langchain.tools import tool
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from langgraph.types import interrupt
from pydantic import BaseModel, Field
from pypdf import PdfReader
from PIL import Image
from config.logging import logger

# Load environment variables
load_dotenv()


class ParsedReceipt(BaseModel):
    """Structured receipt data extracted by LLM"""

    merchant: str | None = Field(None, description="Business/merchant name")

    # Multiple dates for travel receipts
    date: str | None = Field(
        None,
        description="Primary service date (check-in, flight departure, service date) in YYYY-MM-DD format",
    )
    payment_date: str | None = Field(
        None,
        description="Transaction/payment date (when payment was made) in YYYY-MM-DD format",
    )
    end_date: str | None = Field(
        None,
        description="Service end date (check-out, return flight, rental end) in YYYY-MM-DD format",
    )

    total: float | None = Field(None, description="Total amount as number")
    currency: str | None = Field(
        None, description="ISO currency code (NOK, EUR, USD, etc.)"
    )


# === JSON Export Schema (Strict Pydantic models for type-safe JSON) ===


class ReceiptExport(BaseModel):
    """Strict schema for receipt in JSON export"""

    merchant: str = Field(..., description="Business/merchant name")
    date: str = Field(..., description="Primary service date in YYYY-MM-DD format")
    payment_date: str | None = Field(
        None, description="Transaction/payment date in YYYY-MM-DD format"
    )
    end_date: str | None = Field(
        None, description="Service end date in YYYY-MM-DD format"
    )
    total: float = Field(..., description="Original amount")
    currency: str = Field(..., description="ISO currency code (NOK, EUR, USD, etc.)")
    converted_amount: float | None = Field(
        None, description="Amount converted to NOK (if foreign currency)"
    )
    rate: float | None = Field(None, description="Exchange rate used for conversion")
    category: str | None = Field(None, description="Expense category (optional)")
    notes: str | None = Field(None, description="Additional notes (optional)")


class EmployeeMetadata(BaseModel):
    """Employee information"""

    navn: str = Field(..., description="Employee name")
    email: str | None = Field(None, description="Employee email (optional)")
    department: str | None = Field(None, description="Department (optional)")


class ReportMetadata(BaseModel):
    """Report metadata"""

    generated_at: str = Field(..., description="ISO timestamp of generation")
    generated_by: str = Field(
        default="Reiseregning Agent", description="System that generated report"
    )
    version: str = Field(default="1.0", description="Report schema version")
    employee: EmployeeMetadata = Field(..., description="Employee information")


class TravelExport(BaseModel):
    """Travel information for export"""

    purpose: str = Field(..., description="Purpose of travel (work-related)")
    destination: str = Field(..., description="Destination city/location")
    start_date: str | None = Field(None, description="Travel start date (YYYY-MM-DD)")
    end_date: str | None = Field(None, description="Travel end date (YYYY-MM-DD)")
    duration_days: int | None = Field(None, description="Number of days/nights")
    transport_methods: list[str] | None = Field(
        None, description="Transport methods used (fly, bil, tog, etc.)"
    )
    drove_car: bool | None = Field(None, description="Whether car was driven")
    km: int | None = Field(None, description="Kilometers driven (if drove_car=True)")
    km_rate: float | None = Field(None, description="Rate per kilometer (NOK/km)")
    km_allowance: float | None = Field(
        None, description="Total mileage allowance in NOK"
    )
    toll_amount: float | None = Field(None, description="Toll/bompenger amount in NOK")
    start_location: str | None = Field(None, description="Start location for car trip")
    end_location: str | None = Field(None, description="End location for car trip")
    has_daily_allowance: bool | None = Field(
        None, description="Whether daily allowance applies"
    )
    notes: str | None = Field(None, description="Additional travel notes")


class ReportSummary(BaseModel):
    """Summary statistics"""

    total_receipts: int = Field(..., description="Number of receipts")
    total_amount_nok: float = Field(..., description="Total amount in NOK")
    currencies_used: list[str] = Field(..., description="List of currencies used")


class ExpenseReportExport(BaseModel):
    """Complete expense report export schema - STRICT TYPE-SAFE JSON"""

    metadata: ReportMetadata = Field(..., description="Report metadata")
    travel: TravelExport = Field(..., description="Travel information")
    receipts: list[ReceiptExport] = Field(..., description="List of receipts")
    summary: ReportSummary = Field(..., description="Summary statistics")


# === End JSON Export Schema ===


class TravelContext(BaseModel):
    """Structured travel information extracted from free-form user description"""

    destination: str | None = Field(None, description="Destination city/location")
    purpose: str | None = Field(
        None, description="Purpose of travel (must be work-related)"
    )
    transport: str | None = Field(
        None, description="Transport method: bil, fly, tog, or null if not mentioned"
    )
    duration_days: int | None = Field(
        None, description="Number of days/nights, or 0 for day trip"
    )
    has_overnight: bool | None = Field(
        None, description="True if overnight stay, False for day trip"
    )
    has_expenses: bool | None = Field(
        None,
        description="False if user says no expenses/combined private, else True or None",
    )
    drove_car: bool | None = Field(
        None, description="True if user mentions driving car"
    )
    km: int | None = Field(None, description="Kilometers driven if mentioned")
    route: str | None = Field(
        None, description="Route description if mentioned (e.g., 'Oslo to Malmö')"
    )
    date: str | None = Field(None, description="Travel date in YYYY-MM-DD if mentioned")
    additional_notes: str | None = Field(
        None, description="Any other relevant information"
    )


class Clarification(BaseModel):
    """Structured sub-question for web-chat UI rendering

    Follows LangGraph HIL pattern for structured user interaction.
    Frontend can render these as appropriate UI components:
    - yes_no: Two buttons (Ja/Nei)
    - single_select: Radio buttons
    - multi_select: Checkboxes
    - freetext: Text input field

    Example:
        {
            "id": "payment_method",
            "kind": "multi_select",
            "prompt": "Hvilke kvitteringer ble betalt privat?",
            "options": [
                {"id": "blue_bottle", "label": "Blue Bottle Coffee (11.14 USD)"},
                {"id": "hotel", "label": "Hotel Zephyr (455.92 USD)"}
            ],
            "help_text": "Velg alle som du betalte selv og skal refunderes"
        }
    """

    id: str = Field(
        ..., description="Unique identifier for this question (e.g., 'payment_method')"
    )
    kind: str = Field(
        ..., description="Question type: yes_no, single_select, multi_select, freetext"
    )
    prompt: str = Field(..., description="The question text displayed to user")
    options: list[dict[str, str]] = Field(
        default_factory=list, description="List of {id, label} dicts for select types"
    )
    required: bool = Field(default=True, description="Whether answer is required")
    help_text: str = Field(
        default="", description="Optional help text shown below question"
    )


def _extract_text_from_pdf(pdf_data: bytes) -> str:
    """Extract text from PDF bytes. Returns empty string if extraction fails."""
    try:
        reader = PdfReader(BytesIO(pdf_data))
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
        return text.strip()
    except Exception:
        return ""


def _pdf_to_image(pdf_data: bytes) -> bytes:
    """Convert first page of PDF to JPEG image bytes.

    Used for scanned/image-based PDFs that don't have extractable text.

    Args:
        pdf_data: PDF file bytes

    Returns:
        JPEG image bytes of first page
    """
    try:
        from pdf2image import convert_from_bytes

        # Convert first page to image
        images = convert_from_bytes(pdf_data, first_page=1, last_page=1, dpi=200)

        if not images:
            raise ValueError("No pages in PDF")

        # Convert to JPEG bytes
        img = images[0]
        output = BytesIO()
        img.save(output, format="JPEG", quality=85, optimize=True)
        return output.getvalue()

    except Exception as e:
        raise ValueError(f"Failed to convert PDF to image: {e}")


def _is_base64(s: str) -> bool:
    """Check if string looks like base64 encoded data"""
    try:
        if len(s) < 100:  # Too short to be meaningful base64 file
            return False
        # Try to decode
        base64.b64decode(s)
        return True
    except Exception:
        return False


def _compress_image(image_data: bytes, max_size_kb: int = 80) -> bytes:
    """Compress image to reduce token usage for Vision AI

    Args:
        image_data: Raw image bytes
        max_size_kb: Target max size in KB (default 80KB)

    Returns:
        Compressed image bytes as JPEG
    """
    try:
        img = Image.open(BytesIO(image_data))

        # Convert to RGB if needed
        if img.mode in ("RGBA", "LA", "P"):
            background = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode == "P":
                img = img.convert("RGBA")
            background.paste(
                img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None
            )
            img = background
        elif img.mode != "RGB":
            img = img.convert("RGB")

        # Resize if very large (max 1024px width)
        max_width = 1024
        if img.width > max_width:
            ratio = max_width / img.width
            new_size = (max_width, int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)

        # Compress to target size
        output = BytesIO()
        quality = 85

        while quality > 20:
            output.seek(0)
            output.truncate()
            img.save(output, format="JPEG", quality=quality, optimize=True)

            size_kb = output.tell() / 1024
            if size_kb <= max_size_kb:
                break

            quality -= 10

        return output.getvalue()
    except Exception:
        # If compression fails, return original
        return image_data


@tool
def parse_receipt(input_data: str) -> ParsedReceipt:
    """
    Parse receipt from text, image, or PDF and extract structured data using LLM.

    Supports:
    - Plain text receipts
    - Base64-encoded images (JPG, PNG)
    - Base64-encoded PDFs
    - File paths to images or PDFs

    Uses GPT-4o (with vision for images) to extract:
    - Merchant name
    - Date (YYYY-MM-DD format)
    - Total amount
    - Currency (ISO 4217 code)

    Args:
        input_data: Receipt as text, base64 string, or file path

    Returns:
        ParsedReceipt with extracted data (fields may be None if not found)
    """
    logger.info("Parsing receipt...")
    llm = ChatOpenAI(model="gpt-4o", api_key=os.getenv("OPENAI_API_KEY"))

    # Use structured output
    structured_llm = llm.with_structured_output(ParsedReceipt)

    # Determine input type
    is_base64_data = _is_base64(input_data)
    logger.debug(f"Receipt type: {'base64' if is_base64_data else 'text'}")

    if is_base64_data:
        # Decode base64
        try:
            file_data = base64.b64decode(input_data)

            # Check if PDF or image
            if file_data.startswith(b"%PDF"):
                # PDF file
                text = _extract_text_from_pdf(file_data)

                if len(text) > 50:  # Good text extraction
                    logger.debug(f"PDF has extractable text ({len(text)} chars) - using text parsing")
                    # Use text-based parsing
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
                else:
                    # Poor/no text extraction - PDF is likely a scanned image
                    logger.debug("PDF has no extractable text - converting to image for vision parsing")
                    # Convert PDF to image and use vision API instead
                    image_data = _pdf_to_image(file_data)
                    # Now treat it as an image and continue below
                    file_data = image_data

            # Image file (or PDF converted to image) - use vision
            # Compress image first to avoid token limit (171KB → 64KB saves ~100K tokens!)
            logger.debug("Compressing image for vision API...")
            compressed_data = _compress_image(file_data, max_size_kb=80)
            logger.debug(f"Image compressed to {len(compressed_data) / 1024:.1f} KB")

            # Convert to base64 for vision API
            image_b64 = base64.b64encode(compressed_data).decode("utf-8")

            # Use LangChain's HumanMessage format for vision
            message = HumanMessage(
                content=[
                    {
                        "type": "text",
                        "text": """Analyze this receipt image carefully and extract:
- merchant: The business/merchant name (company name, hotel name, airline, car rental, etc.)

DATES - Extract up to THREE different dates if visible (be very thorough):
- date: PRIMARY service date in YYYY-MM-DD format. This is:
  * For hotels: Check-in date
  * For flights: Departure date (outbound flight)
  * For car rental: Rental start date
  * For general purchases: Service/delivery date
  * Look for: "Check-in", "Arrival", "Departure", "Service Date", "Stay Date"

- payment_date: TRANSACTION/PAYMENT date in YYYY-MM-DD format when money was charged:
  * Look for: "Transaction Date", "Payment Date", "Charge Date", "Billed Date", "Invoice Date"
  * Often at the bottom of receipt or near card number
  * May be different from service date (e.g., paid in advance)

- end_date: SERVICE END date in YYYY-MM-DD format (only for multi-day services):
  * For hotels: Check-out date
  * For flights: Return date (if round-trip shown)
  * For car rental: Return date
  * Look for: "Check-out", "Return", "End Date", "Until"
  * Set to null if this is a single-day/one-time purchase

- total: The total amount as a number (the final amount charged)
- currency: ISO currency code (EUR, NOK, USD, etc.)

IMPORTANT: Be very thorough when looking for dates. Check:
- Header and footer areas
- Next to guest/customer info
- Near confirmation numbers
- In date ranges (e.g., "Oct 29-30, 2025" means date=2025-10-29, end_date=2025-10-30)
- Multiple formats: "10/29/2025", "29-Oct-2025", "October 29, 2025", etc.

If you cannot find a specific date field, set it to null. But try hard to find at least ONE date!""",
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                    },
                ]
            )

            # Use vision with structured output
            logger.debug("Calling vision API for receipt parsing...")
            result = structured_llm.invoke([message])
            logger.info(f"Receipt parsed: {result.merchant or 'Unknown'} - {result.total} {result.currency or 'NOK'}")
            return result

        except Exception as e:
            # If base64 parsing failed, return empty receipt
            # Don't fall through to text parsing with base64 data!
            logger.error(f"Failed to parse receipt: {e}")
            return ParsedReceipt(
                merchant=None,
                date=None,
                payment_date=None,
                end_date=None,
                total=None,
                currency=None,
            )

    # Default: treat as plain text (only if not base64)
    prompt = f"""Extract receipt information from the following text:

{input_data}

Return structured data with:
- merchant: The business/merchant name (or null if not found)
- date: Transaction date in YYYY-MM-DD format (or null if not found)
- total: The total amount as a number (or null if not found)
- currency: ISO currency code like "NOK", "EUR", "USD" (or null if not found)

If you cannot find a field, return null for that field.
"""

    result = structured_llm.invoke(prompt)
    return result


class TravelInfoExtraction(BaseModel):
    """Structured extraction of travel information from receipts"""

    destination: str | None = Field(
        description="City or country extracted from hotel names, flight routes, merchant locations"
    )
    start_date: str | None = Field(
        description="Earliest date from receipts or flight departure (YYYY-MM-DD)"
    )
    end_date: str | None = Field(
        description="Latest date or flight return (YYYY-MM-DD)"
    )
    purpose: str | None = Field(
        description="Business purpose - extract exact conference/event name if present"
    )
    duration_nights: int = Field(
        description="Number of nights stayed (NOT days). 3-day trip = 2 nights"
    )
    transport_methods: list[str] = Field(
        default_factory=list,
        description="Transport methods extracted from merchant names: fly, taxi, train, car rental",
    )
    has_hotel: bool = Field(
        default=False, description="Does the trip include a hotel receipt?"
    )
    has_conference: bool = Field(
        default=False, description="Is there a conference registration?"
    )
    confidence: str = Field(description="Confidence level: high, medium, or low")
    missing_info: list[str] = Field(
        default_factory=list, description="What information is still needed from user"
    )


@tool
def extract_travel_info_from_receipts(receipts_json: str) -> dict:
    """Extract travel information from parsed receipts using AI reflection.

    Analyzes receipts to infer:
    - Destination (from hotel, flights, merchant locations)
    - Dates (from flight dates, hotel check-in/out)
    - Purpose (from conference registrations, etc.)
    - Transport (from flight/uber/train tickets)
    - Duration (from hotel nights, flight dates)

    Args:
        receipts_json: JSON string of parsed receipts with merchant, date, total, currency

    Returns:
        Dict with extracted info and confidence scores
    """
    import json

    logger.info("Extracting travel info from receipts using AI reflection...")
    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    structured_llm = llm.with_structured_output(TravelInfoExtraction)

    prompt = f"""Analyze these receipts and extract travel information:

{receipts_json}

CRITICAL INSTRUCTIONS:

1. **Destination**: Extract from hotel names, flight routes, merchant locations
2. **Travel dates**:
   - start_date: Use earliest receipt date or flight departure
   - end_date: Use latest receipt date or hotel checkout

3. **Purpose**: Extract exact conference/event name if present

4. **Duration (nights)**: Count actual hotel nights!
   - Identify consecutive receipt dates (dates within 1 day of each other)
   - FORMULA: nights = (last_consecutive_date - first_consecutive_date) in days
   - Ignore dates with >2 day gaps from the consecutive cluster
   - Examples:
     * Receipts on Oct 27, 28, 29 → 2 nights (29-27 = 2 nights)
     * Receipts on May 15, 16, 17 → 2 nights (17-15 = 2 nights)
     * Receipts on Oct 15 (flight) and Oct 27, 28, 29 (hotel) → 2 nights (ignore Oct 15, use 27-29)
     * Receipt on Jan 10 and Jan 15 (5 day gap, not consecutive) → 0 nights
     * Same-day trip → 0 nights

5. **Transport**: CRITICAL - Extract from merchant names!
   - "SAS", "Scandinavian Airlines", "Norwegian", "Lufthansa" → "fly"
   - "Uber", "Lyft", "Taxi" → "taxi"
   - "NSB", "VY", "Amtrak" → "train"
   - "Hertz", "Avis", "Enterprise" → "car rental"

6. **Confidence**: Set to "high" if clear, "medium" if inferred, "low" if unclear
7. **Missing info**: List what you still need to know from the user (e.g., exact duration if unclear)
"""

    result = structured_llm.invoke(prompt)

    # Convert Pydantic model to dict
    result_dict = result.model_dump()
    logger.info(f"Travel info extracted: {result_dict.get('destination', 'Unknown')} - confidence: {result_dict.get('confidence', 'unknown')}")
    return result_dict


@tool
def parse_travel_description(description: str) -> TravelContext:
    """
    Parse free-form travel description from user and extract structured information.

    This helps understand the context of the trip BEFORE asking specific questions.
    Only ask follow-up questions for information NOT found here.

    Examples:
    - "Dagstur til Malmö, spiste lunsj med kunde. Ingen reisekostnad da jeg kombinerte det med privat reise"
      → {destination: "Malmö", purpose: "kundebesøk", duration_days: 0, has_overnight: False, has_expenses: False}

    - "Konferanse i Stockholm 15-17. mai, fløy dit, overnattet 2 netter"
      → {destination: "Stockholm", purpose: "konferanse", transport: "fly", duration_days: 2, has_overnight: True, date: "2025-05-15"}

    - "Kjørte til Trondheim for møte, ca 500 km hver vei"
      → {destination: "Trondheim", purpose: "møte", transport: "bil", drove_car: True, km: 1000, route: "Oslo-Trondheim"}

    Args:
        description: Free-form text describing the trip

    Returns:
        TravelContext with all information that could be extracted (fields are None if not found)
    """
    llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0.3,  # Low for consistent structured extraction
        api_key=os.getenv("OPENAI_API_KEY"),
    )

    structured_llm = llm.with_structured_output(TravelContext)

    prompt = f"""Analyze this travel description and extract as much information as possible:

"{description}"

Extract:
- destination: City/location (e.g., "Malmö", "Stockholm")
- purpose: WHY they traveled (must be work-related like "kundebesøk", "konferanse", "møte", etc.)
- transport: HOW they traveled ("bil", "fly", "tog", "annet", or null if not mentioned)
- duration_days: Number of days/nights (0 for day trip, 1 for one night, etc.)
- has_overnight: True if overnight stay, False for day trip
- has_expenses: False if they say "ingen reisekostnad", "kombinert privat", "firmabetalt", else null
- drove_car: True if they mention driving/kjørte bil
- km: Number of kilometers if mentioned
- route: Route description if mentioned (e.g., "Oslo til Trondheim")
- date: Date in YYYY-MM-DD format if mentioned (or parse from "15. mai" → "2025-05-15")
- additional_notes: Any other relevant details

Be intelligent:
- "dagstur" → duration_days=0, has_overnight=False
- "overnattet 2 netter" → duration_days=2, has_overnight=True
- "kunde" / "kundebesøk" / "møtte kunde" → purpose="kundebesøk"
- "kombinert privat" / "ingen reisekostnad" → has_expenses=False
- "kjørte" / "bil" → transport="bil", drove_car=True
- "fløy" / "fly" → transport="fly"

Set fields to null if not mentioned in the description.
"""

    result = structured_llm.invoke(prompt)
    return result


@tool
def ask_user(
    question: str, context: str = "", clarifications: list[dict] = None
) -> str:
    """
    Ask the user for information with optional structured sub-questions.
    Pauses agent execution until user responds.

    Logger note: This tool triggers a human-in-the-loop interrupt.

    This tool triggers Human-in-the-Loop (HIL) interrupt following LangGraph pattern.
    The agent will pause and wait for the user to provide an answer via the API.

    Frontend can render clarifications as appropriate UI components:
    - kind="yes_no": Two buttons (Ja/Nei)
    - kind="single_select": Radio buttons
    - kind="multi_select": Checkboxes
    - kind="freetext": Text input field

    Args:
        question: Clear main question to ask the user (e.g., "Stemmer dette?")
        context: Optional context/summary shown to user
        clarifications: Optional list of structured sub-questions. Each dict should have:
            - id: str (unique identifier, e.g., "payment_method")
            - kind: str (yes_no, single_select, multi_select, freetext)
            - prompt: str (question text)
            - options: list[dict] (for select types: [{"id": "x", "label": "X"}])
            - help_text: str (optional help text)

    Example:
        ask_user(
            question="Stemmer informasjonen jeg har samlet?",
            context="Jeg ser dette er reise til San Francisco 27-29 okt...",
            clarifications=[
                {
                    "id": "payment_method",
                    "kind": "multi_select",
                    "prompt": "Hvilke kvitteringer ble betalt privat?",
                    "options": [
                        {"id": "blue_bottle", "label": "Blue Bottle Coffee (11.14 USD)"},
                        {"id": "hotel", "label": "Hotel Zephyr (455.92 USD)"}
                    ],
                    "help_text": "Velg alle som skal refunderes"
                }
            ]
        )

    Returns:
        User's answer as string (can be freetext or structured, agent can parse both)
    """
    # Build interrupt payload
    payload = {"question": question, "context": context}

    # Add clarifications if provided
    if clarifications:
        payload["clarifications"] = clarifications
        logger.info(f"Asking user: {question} (with {len(clarifications)} clarifications)")
    else:
        logger.info(f"Asking user: {question}")

    # LangGraph interrupt - pauses execution and returns control to caller
    # When agent is resumed with Command(resume=<answer>), this returns the answer
    logger.debug("Triggering interrupt for human-in-the-loop...")
    response = interrupt(payload)
    logger.info(f"User responded (answer length: {len(str(response))} chars)")

    return response


# Currency rate cache: {(from_currency, to_currency, date): rate_data}
_currency_rate_cache = {}


@tool
def convert_currency(
    amount: float, from_currency: str, to_currency: str, date: str
) -> dict:
    """
    Convert amount between currencies using historical exchange rates.

    Uses historical rates from the specified date to ensure accurate conversion
    for past expenses. Essential for travel expense reports with foreign currency.
    Uses Frankfurter API (European Central Bank data, free and open source).

    Caches rates to avoid redundant API calls for same currency/date combinations.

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
            "converted_amount": 275.26,
            "converted_currency": "NOK",
            "rate": 11.713,
            "rate_date": "2025-01-03"
        }
    """
    logger.info(f"Converting {amount} {from_currency} to {to_currency} (date: {date})")

    # Check cache first
    cache_key = (from_currency, to_currency, date)
    if cache_key in _currency_rate_cache:
        cached_data = _currency_rate_cache[cache_key]
        logger.debug(f"Using cached exchange rate: {cached_data['rate']}")
        # Use cached rate but recalculate amount (amount may differ)
        return {
            "original_amount": amount,
            "original_currency": from_currency,
            "converted_amount": amount * cached_data["rate"],
            "converted_currency": to_currency,
            "rate": cached_data["rate"],
            "rate_date": cached_data["rate_date"],
        }

    # Use Frankfurter API (free, no API key needed, uses ECB data)
    url = f"https://api.frankfurter.app/{date}"
    params = {"from": from_currency, "to": to_currency}

    logger.debug(f"Fetching exchange rate from Frankfurter API: {url}")
    try:
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        rates_data = response.json()
    except requests.RequestException as e:
        logger.error(f"Failed to fetch exchange rates: {e}")
        raise ValueError(f"Failed to fetch exchange rates: {e}")

    rate = rates_data.get("rates", {}).get(to_currency)

    if not rate:
        raise ValueError(f"Exchange rate not available for {to_currency} on {date}")

    # Get the actual date used (API may return closest available date)
    actual_date = rates_data.get("date", date)

    # Cache the rate
    _currency_rate_cache[cache_key] = {"rate": rate, "rate_date": actual_date}
    logger.info(f"Exchange rate: 1 {from_currency} = {rate} {to_currency} (date: {actual_date})")

    return {
        "original_amount": amount,
        "original_currency": from_currency,
        "converted_amount": amount * rate,
        "converted_currency": to_currency,
        "rate": rate,
        "rate_date": actual_date,
    }


@tool
def validate_expense_data(
    receipts: list[dict], travel_data: dict, metadata: dict
) -> dict:
    """
    Validate expense report data before generating final report.

    Checks for missing information, unreasonable amounts, and inconsistencies.
    Returns validation result with issues that need clarification.

    Logger note: Critical validation step before report generation.

    Args:
        receipts: List of parsed receipts
        travel_data: Travel information (purpose, destination, transport, etc.)
        metadata: User metadata (navn)

    Returns:
        Dict with:
        - status: "ok" or "needs_clarification"
        - issues: List of specific questions/clarifications needed
        - warnings: List of non-blocking warnings

    Example:
        validate_expense_data(
            receipts=[{"merchant": "Milano", "total": 23.50, "currency": "EUR", "date": "2025-05-10"}],
            travel_data={"purpose": "Kundebesøk", "destination": "Milano"},
            metadata={"navn": "Arild"}
        )
        → {"status": "ok", "issues": [], "warnings": []}
    """
    logger.info(f"Validating expense data: {len(receipts)} receipts, destination={travel_data.get('destination', 'N/A')}")
    issues = []
    warnings = []

    # Check required metadata
    if not metadata.get("navn"):
        issues.append("Mangler navn på den reisende")
        logger.warning("Validation issue: Missing navn")

    # Check required travel data
    if not travel_data.get("purpose"):
        issues.append("Formål med reisen er ikke spesifisert")

    if not travel_data.get("destination"):
        issues.append("Destinasjon mangler")

    # CRITICAL: Skatteetaten § 5-1-3 - "dokumentasjonsplikt"
    # If user wants REFUND for expenses → MUST have receipts!
    #
    # Valid scenarios WITHOUT receipts:
    # 1. Only claiming mileage allowance (km-godtgjørelse) - no receipts needed
    # 2. No refund claim at all (everything company-paid) - this is just a travel report

    has_receipts = receipts and len(receipts) > 0
    only_mileage = travel_data.get("drove_car") and not has_receipts
    claims_refund = travel_data.get("has_expenses", False) or travel_data.get(
        "claims_refund", False
    )

    # If user explicitly claims to have expenses/wants refund BUT provides NO receipts
    if claims_refund and not has_receipts and not only_mileage:
        issues.append(
            "⚠️ MANGLER KVITTERINGER: Du ønsker refusjon for utlegg, men ingen kvitteringer er lastet opp. "
            "Skatteetaten § 5-1-3 krever dokumentasjon for alle refusjonskrav. "
            "Enten: (1) Last opp kvitteringer, eller (2) hvis firmaet betalte alt, trenger du ikke refusjon."
        )

    # Check receipts for reasonableness (not too strict!)
    for i, receipt in enumerate(receipts, 1):
        amount = receipt.get("total", 0)

        # Only flag extremely unreasonable amounts (very loose check)
        if amount > 10000:
            warnings.append(
                f"Kvittering {i}: Beløp {amount} virker høyt. Er dette riktig?"
            )

        # Check for missing critical data
        if not receipt.get("date"):
            issues.append(f"Kvittering {i}: Mangler dato")

        if not receipt.get("merchant"):
            warnings.append(f"Kvittering {i}: Mangler leverandør/sted")

    # Check transport logic
    if travel_data.get("drove_car"):
        if not travel_data.get("km"):
            issues.append("Du sa du kjørte bil, men antall km mangler")
        if not travel_data.get("start_location") or not travel_data.get("end_location"):
            warnings.append("Rute (fra-til) mangler for bilreise")

    # Check if transport receipts exist but transport_methods not populated
    transport_keywords = [
        "sas",
        "norwegian",
        "lufthansa",
        "airline",
        "uber",
        "lyft",
        "taxi",
        "nsb",
        "vy",
        "train",
        "hertz",
        "avis",
        "car rental",
        "flight",
        "fly",
    ]

    has_transport_receipt = any(
        any(
            keyword in receipt.get("merchant", "").lower()
            for keyword in transport_keywords
        )
        for receipt in receipts
    )

    if has_transport_receipt:
        transport_methods = travel_data.get("transport_methods", [])
        if not transport_methods or len(transport_methods) == 0:
            warnings.append(
                "Kvitteringer indikerer transport (fly/taxi), men transportmetode er ikke registrert"
            )

    # Check daily allowance logic
    if travel_data.get("has_daily_allowance"):
        if not travel_data.get("days"):
            issues.append("Diettsatser skal beregnes, men antall døgn mangler")

    # Determine status
    if issues:
        status = "needs_clarification"
        logger.warning(f"Validation failed: {len(issues)} issues, {len(warnings)} warnings")
    else:
        status = "ok"
        logger.info(f"Validation passed ({len(warnings)} warnings)")

    return {"status": status, "issues": issues, "warnings": warnings}


@tool
def generate_report(receipts: list[dict], travel_data: dict, metadata: dict) -> str:
    """
    Generate professional Norwegian expense report (reiseregning) compliant with Skatteetaten requirements.

    Args:
        receipts: List of parsed receipts (dict with merchant, date, total, currency, converted_amount, rate)
        travel_data: Travel information (purpose, destination, drove_car, km, start_location, end_location)
        metadata: User metadata (navn)

    Returns:
        Markdown formatted professional expense report

    Example:
        receipts = [{"merchant": "Lunsj Milano", "date": "2025-05-10", "total": 23.50,
                     "currency": "EUR", "converted_amount": 274.30, "rate": 11.67}]
        travel_data = {"purpose": "Kundebesøk", "destination": "Milano", "drove_car": False}
        metadata = {"navn": "Arild"}
    """
    from datetime import datetime

    # Build markdown report
    md = "# Reiseregning\n\n"

    # Report date
    report_date = datetime.now().strftime("%d.%m.%Y")
    md += f"**Opprettet:** {report_date}\n\n"

    # Employee info
    md += "## Ansatt\n\n"
    md += f"**Navn:** {metadata.get('navn', 'N/A')}\n\n"

    # Travel information (required by Skatteetaten)
    md += "## Reiseinformasjon\n\n"
    md += f"**Formål:** {travel_data.get('purpose', 'Ikke spesifisert')}\n\n"
    md += f"**Destinasjon:** {travel_data.get('destination', 'Ikke spesifisert')}\n\n"

    # Transport details - handle both transport (string) and transport_methods (list)
    transport_methods = travel_data.get("transport_methods", [])
    transport_str = travel_data.get("transport", None)

    # Build transport display string
    if transport_methods and len(transport_methods) > 0:
        transport = ", ".join(transport_methods)
    elif transport_str:
        transport = transport_str
    else:
        transport = "Ikke spesifisert"

    if travel_data.get("drove_car"):
        md += f"**Transport:** {transport} (bil)\n\n"
        md += f"**Rute:** {travel_data.get('start_location', 'N/A')} → {travel_data.get('end_location', 'N/A')}\n\n"
        km = travel_data.get("km", 0)
        md += f"**Kilometer:** {km} km\n\n"
        # Calculate mileage allowance (2025 rate: 4.70 kr/km for first 10000 km)
        if km > 0:
            km_rate = 4.70
            km_allowance = km * km_rate
            md += (
                f"**Kjøregodtgjørelse:** {km_allowance:.2f} NOK (@ {km_rate} kr/km)\n\n"
            )
        # Add toll/bompenger if specified
        toll_amount = travel_data.get("toll_amount", 0)
        if toll_amount and toll_amount > 0:
            md += f"**Bompenger:** {toll_amount:.2f} NOK\n\n"
    else:
        md += f"**Transport:** {transport}\n\n"

    # Expenses section
    md += "## Utlegg\n\n"

    if not receipts:
        md += "*Ingen utlegg registrert*\n\n"
        total_nok = 0.0
    else:
        md += "| Dato | Beskrivelse | Beløp | I NOK |\n"
        md += "|------|-------------|-------|-------|\n"

        total_nok = 0.0
        receipts_with_notes = []  # Track receipts that have notes

        for idx, receipt in enumerate(receipts):
            date = receipt.get("date", "N/A")
            merchant = receipt.get("merchant", "N/A")
            amount = receipt.get("total", 0)
            currency = receipt.get("currency", "NOK")
            notes = receipt.get("notes")  # Get optional notes

            # Format amount display
            if currency == "NOK":
                amount_display = f"{amount:.2f} NOK"
                amount_nok = amount
                nok_display = "-"  # No conversion needed for NOK
            elif "converted_amount" in receipt and "rate" in receipt:
                amount_nok = receipt["converted_amount"]
                rate = receipt["rate"]
                amount_display = f"{amount:.2f} {currency}"
                nok_display = f"{amount_nok:.2f} NOK (kurs: {rate})"
            else:
                amount_display = f"{amount} {currency}"
                amount_nok = amount
                nok_display = "⚠️ Mangler konvertering"

            md += f"| {date} | {merchant} | {amount_display} | {nok_display} |\n"
            total_nok += amount_nok

            # Track if this receipt has notes
            if notes:
                receipts_with_notes.append((idx + 1, merchant, notes))

        md += "\n"

        # Add notes section if any receipts have notes
        if receipts_with_notes:
            md += "### Tilleggsinformasjon\n\n"
            for num, merchant, notes in receipts_with_notes:
                md += f"**{num}. {merchant}:** {notes}\n\n"

    # Add mileage allowance to total if applicable
    if travel_data.get("drove_car") and travel_data.get("km", 0) > 0:
        km_allowance = travel_data.get("km", 0) * 4.70
        total_nok += km_allowance

    # Add toll/bompenger to total if applicable
    toll_amount = travel_data.get("toll_amount", 0)
    if toll_amount and toll_amount > 0:
        total_nok += toll_amount

    # Add daily allowance (diettsatser) if applicable
    daily_allowance = 0.0
    if travel_data.get("has_daily_allowance") and travel_data.get("days", 0) > 0:
        days = travel_data.get("days", 0)
        # 2025 rates: 356 NOK/day domestic, higher for international
        destination = travel_data.get("destination", "")
        is_norway = any(
            city in destination.lower()
            for city in ["oslo", "bergen", "trondheim", "stavanger", "norge", "norway"]
        )

        if is_norway:
            rate = 356  # Domestic rate 2025
        else:
            rate = 532  # International rate 2025 (approximate, varies by country)

        daily_allowance = days * rate
        total_nok += daily_allowance

        # Add section for daily allowance
        md += "## Diettsatser (Dagpenger)\n\n"
        md += f"**Antall døgn:** {days}\n\n"
        md += f"**Sats:** {rate} NOK/døgn ({'innenlands' if is_norway else 'utenlands'})\n\n"
        md += f"**Totalt:** {daily_allowance:.2f} NOK\n\n"

    # Total section
    md += "## Totalt til utbetaling\n\n"
    md += f"**{total_nok:.2f} NOK**\n\n"

    # Footer with compliance note
    md += "---\n\n"
    md += "*Reiseregningen er utarbeidet i henhold til Statens reiseregulativ og Skatteetatens krav til dokumentasjon.*\n"

    return md


@tool
def generate_pdf(
    report_markdown: str,
    receipts: list[dict] = None,
    travel_data: dict = None,
    metadata: dict = None,
    output_path: str = "reiseregning.pdf",
    thread_id: str = None,
) -> str:
    """
    Generate professional PDF expense report from markdown and data.

    Logger note: Creates PDF file with reportlab.

    Creates a PDF file with proper formatting, tables, and Norwegian compliance.
    Uses reportlab for PDF generation.

    Args:
        report_markdown: The markdown report (from generate_report tool)
        receipts: List of receipt dicts (for table generation)
        travel_data: Travel information dict
        metadata: User metadata
        output_path: Output file path (default: "reiseregning.pdf")

    Returns:
        Path to generated PDF file

    Example:
        generate_pdf(report_md, receipts, travel_data, metadata)
        → "reiseregning.pdf"
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        SimpleDocTemplate,
        Table,
        TableStyle,
        Paragraph,
        Spacer,
    )
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from datetime import datetime

    # Handle None defaults - try to parse from markdown if not provided
    if receipts is None or travel_data is None or metadata is None:
        import re

        # Parse from markdown
        parsed_receipts = []
        parsed_travel = {}
        parsed_metadata = {}

        # Extract employee name
        name_match = re.search(r"\*\*Navn:\*\*\s*(.+)", report_markdown)
        if name_match:
            parsed_metadata["navn"] = name_match.group(1).strip()

        # Extract travel info
        purpose_match = re.search(r"\*\*Formål:\*\*\s*(.+)", report_markdown)
        if purpose_match:
            parsed_travel["purpose"] = purpose_match.group(1).strip()

        dest_match = re.search(r"\*\*Destinasjon:\*\*\s*(.+)", report_markdown)
        if dest_match:
            parsed_travel["destination"] = dest_match.group(1).strip()

        transport_match = re.search(r"\*\*Transport:\*\*\s*(.+)", report_markdown)
        if transport_match:
            transport_str = transport_match.group(1).strip()
            if transport_str != "Ikke spesifisert":
                parsed_travel["transport_methods"] = [
                    t.strip() for t in transport_str.split(",")
                ]

        # Parse table rows
        table_pattern = r"\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*(.+?)\s*\|\s*([\d.]+)\s+(\w+)\s*\|\s*([\d.]+)\s+NOK(?:\s*\(kurs:\s*([\d.]+)\))?\s*\|"
        for match in re.finditer(table_pattern, report_markdown):
            date, merchant, amount, currency, nok_amount, rate = match.groups()
            receipt = {
                "date": date,
                "merchant": merchant.strip(),
                "total": float(amount),
                "currency": currency,
                "converted_amount": float(nok_amount),
            }
            if rate:
                receipt["rate"] = float(rate)
            parsed_receipts.append(receipt)

        # Use parsed data if original is None
        if receipts is None:
            receipts = parsed_receipts
        if travel_data is None:
            travel_data = parsed_travel
        if metadata is None:
            metadata = parsed_metadata

    # Ensure defaults for any still-None values
    if receipts is None:
        receipts = []
    if travel_data is None:
        travel_data = {}
    if metadata is None:
        metadata = {}

    # Create PDF document with custom page template for logo
    from pathlib import Path
    from svglib.svglib import svg2rlg
    from reportlab.platypus import PageTemplate, Frame

    def add_logo_header(canvas, doc):
        """Add logo to top right of every page"""
        canvas.saveState()

        # Use PNG version instead of SVG - much simpler and more reliable
        logo_path = Path(__file__).parent.parent / "assets" / "agens-logo-dark.png"
        if logo_path.exists():
            try:
                from reportlab.lib.utils import ImageReader

                # Target size: 2cm width (slightly larger)
                logo_width = 2 * cm
                logo_height = 2 * cm  # Square

                # Position at top right
                x = A4[0] - 2 * cm - logo_width
                y = A4[1] - 2 * cm - logo_height

                # Draw image - simple and reliable
                canvas.drawImage(
                    str(logo_path),
                    x, y,
                    width=logo_width,
                    height=logo_height,
                    preserveAspectRatio=True,
                    mask='auto'
                )

            except Exception as e:
                import logging
                logging.warning(f"Failed to render logo: {e}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    # Add custom page template with logo
    frame = Frame(
        doc.leftMargin,
        doc.bottomMargin,
        doc.width,
        doc.height,
        id='normal'
    )
    template = PageTemplate(id='withLogo', frames=[frame], onPage=add_logo_header)
    doc.addPageTemplates([template])

    story = []

    # Styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CustomTitle",
        parent=styles["Heading1"],
        fontSize=24,
        textColor=colors.HexColor("#2c3e50"),
        spaceAfter=30,
    )
    heading_style = ParagraphStyle(
        "CustomHeading",
        parent=styles["Heading2"],
        fontSize=14,
        textColor=colors.HexColor("#34495e"),
        spaceAfter=12,
        spaceBefore=12,
    )
    normal_style = styles["Normal"]

    # Title
    story.append(Paragraph("Reiseregning", title_style))
    story.append(Spacer(1, 0.5 * cm))

    # Report date
    report_date = datetime.now().strftime("%d.%m.%Y")
    story.append(Paragraph(f"<b>Opprettet:</b> {report_date}", normal_style))
    story.append(Spacer(1, 0.5 * cm))

    # Employee info
    story.append(Paragraph("Ansatt", heading_style))
    story.append(Paragraph(f"<b>Navn:</b> {metadata.get('navn', 'N/A')}", normal_style))
    story.append(Spacer(1, 0.5 * cm))

    # Travel information
    story.append(Paragraph("Reiseinformasjon", heading_style))
    story.append(
        Paragraph(
            f"<b>Formål:</b> {travel_data.get('purpose', 'Ikke spesifisert')}",
            normal_style,
        )
    )
    story.append(
        Paragraph(
            f"<b>Destinasjon:</b> {travel_data.get('destination', 'Ikke spesifisert')}",
            normal_style,
        )
    )

    # Transport
    transport_methods = travel_data.get("transport_methods", [])
    transport_str = travel_data.get("transport", None)
    if transport_methods and len(transport_methods) > 0:
        transport = ", ".join(transport_methods)
    elif transport_str:
        transport = transport_str
    else:
        transport = "Ikke spesifisert"

    story.append(Paragraph(f"<b>Transport:</b> {transport}", normal_style))

    # Mileage allowance section (if car was used)
    if travel_data.get("drove_car") and travel_data.get("km"):
        story.append(Spacer(1, 0.3 * cm))

        # Route
        route = travel_data.get("route", "")
        if route:
            story.append(Paragraph(f"<b>Rute:</b> {route}", normal_style))

        # Kilometers
        km = travel_data.get("km", 0)
        story.append(Paragraph(f"<b>Kilometer:</b> {km} km", normal_style))

        # Mileage rate and allowance
        km_rate = travel_data.get("km_rate", 4.7)
        km_allowance = travel_data.get("km_allowance", km * km_rate)
        story.append(
            Paragraph(
                f"<b>Kjøregodtgjørelse:</b> {km_allowance:.2f} NOK (@ {km_rate} kr/km)",
                normal_style,
            )
        )

        # Toll amount if applicable
        toll_amount = travel_data.get("toll_amount", 0)
        if toll_amount > 0:
            story.append(
                Paragraph(
                    f"<b>Bompenger:</b> {toll_amount:.2f} NOK",
                    normal_style,
                )
            )

    story.append(Spacer(1, 0.5 * cm))

    # Expenses table
    story.append(Paragraph("Utlegg", heading_style))

    if not receipts:
        story.append(Paragraph("<i>Ingen utlegg registrert</i>", normal_style))
        total_nok = 0.0
    else:
        # Build table data
        table_data = [["Dato", "Beskrivelse", "Beløp", "I NOK"]]

        total_nok = 0.0
        for receipt in receipts:
            date = receipt.get("date", "N/A")
            merchant = receipt.get("merchant", "N/A")
            amount = receipt.get("total", 0)
            currency = receipt.get("currency", "NOK")

            if currency == "NOK":
                amount_display = f"{amount:.2f} NOK"
                amount_nok = amount
                nok_display = ""  # Don't show NOK conversion when already in NOK
            elif "converted_amount" in receipt and "rate" in receipt:
                amount_nok = receipt["converted_amount"]
                rate = receipt["rate"]
                amount_display = f"{amount:.2f} {currency}"
                nok_display = f"{amount_nok:.2f} NOK\n(kurs: {rate})"
            else:
                amount_display = f"{amount} {currency}"
                amount_nok = amount
                nok_display = "Mangler konvertering"

            table_data.append([date, merchant, amount_display, nok_display])
            total_nok += amount_nok

        # Create table
        table = Table(table_data, colWidths=[3 * cm, 6 * cm, 3.5 * cm, 4 * cm])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#34495e")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
                    ("BACKGROUND", (0, 1), (-1, -1), colors.beige),
                    ("GRID", (0, 0), (-1, -1), 1, colors.black),
                ]
            )
        )
        story.append(table)

    story.append(Spacer(1, 0.5 * cm))

    # Add mileage allowance and toll to total
    km_allowance = 0
    toll_amount = 0
    if travel_data.get("drove_car") and travel_data.get("km"):
        km = travel_data.get("km", 0)
        km_rate = travel_data.get("km_rate", 4.7)
        km_allowance = travel_data.get("km_allowance", km * km_rate)
        toll_amount = travel_data.get("toll_amount", 0)
        total_nok += km_allowance + toll_amount

    # Total
    story.append(Paragraph("Totalt til utbetaling", heading_style))
    story.append(
        Paragraph(
            f"<b>{total_nok:.2f} NOK</b>",
            ParagraphStyle(
                "Total",
                parent=normal_style,
                fontSize=16,
                textColor=colors.HexColor("#27ae60"),
            ),
        )
    )
    story.append(Spacer(1, 1 * cm))

    # Footer
    story.append(
        Paragraph(
            "<i>Reiseregningen er utarbeidet i henhold til Statens reiseregulativ og Skatteetatens krav til dokumentasjon.</i>",
            normal_style,
        )
    )

    # Add attachments (receipt images/PDFs) if thread_id is provided
    temp_files_to_cleanup = []  # Track temp files for cleanup after PDF is built

    if thread_id and receipts:
        from reportlab.platypus import PageBreak, Image
        from pathlib import Path
        import os

        uploads_dir = Path("../files") / thread_id / "uploads"

        if uploads_dir.exists():
            # Get list of uploaded files
            uploaded_files = sorted(uploads_dir.glob("*"))

            for idx, receipt in enumerate(receipts, 1):
                # Try to find matching file by checking if filename contains merchant or date
                merchant = receipt.get("merchant", "Unknown")
                date = receipt.get("date", "")

                # Find the file - for now, just use order (assuming receipts match upload order)
                if idx - 1 < len(uploaded_files):
                    file_path = uploaded_files[idx - 1]

                    # Add page break before each attachment
                    story.append(PageBreak())

                    # Attachment header
                    story.append(Paragraph(f"Vedlegg {idx}: {merchant}", heading_style))
                    story.append(Spacer(1, 0.3 * cm))

                    # Receipt details
                    story.append(Paragraph(f"<b>Dato:</b> {receipt.get('date', 'N/A')}", normal_style))
                    story.append(Paragraph(f"<b>Beløp:</b> {receipt.get('total', 0):.2f} {receipt.get('currency', 'NOK')}", normal_style))
                    if receipt.get("currency") != "NOK" and "converted_amount" in receipt:
                        story.append(Paragraph(f"<b>Omregnet:</b> {receipt['converted_amount']:.2f} NOK (kurs: {receipt.get('rate', 'N/A')})", normal_style))
                    story.append(Spacer(1, 0.5 * cm))

                    # Add the image/PDF
                    try:
                        if file_path.suffix.lower() == '.pdf':
                            # Convert PDF pages to images
                            from pdf2image import convert_from_path
                            images = convert_from_path(str(file_path), dpi=150)

                            for page_num, img in enumerate(images, 1):
                                if page_num > 1:
                                    story.append(Spacer(1, 0.3 * cm))
                                    story.append(Paragraph(f"<i>Side {page_num}</i>", normal_style))
                                    story.append(Spacer(1, 0.2 * cm))

                                # Save PIL image to temp file
                                import tempfile
                                with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
                                    img.save(tmp.name, 'JPEG', quality=85)
                                    tmp_path = tmp.name

                                # Track temp file for cleanup AFTER PDF is built
                                temp_files_to_cleanup.append(tmp_path)

                                # Calculate size to fit on page
                                max_width = doc.width
                                max_height = doc.height - 5 * cm  # Leave room for header

                                img_width, img_height = img.size
                                aspect = img_height / img_width

                                if img_width > max_width:
                                    img_width = max_width
                                    img_height = img_width * aspect

                                if img_height > max_height:
                                    img_height = max_height
                                    img_width = img_height / aspect

                                story.append(Image(tmp_path, width=img_width, height=img_height))

                                # Page break between PDF pages
                                if page_num < len(images):
                                    story.append(PageBreak())
                        else:
                            # Handle image files (JPG, PNG, etc.)
                            # Calculate size to fit on page
                            max_width = doc.width
                            max_height = doc.height - 5 * cm  # Leave room for header

                            # Get image dimensions
                            from PIL import Image as PILImage
                            with PILImage.open(file_path) as img:
                                img_width, img_height = img.size
                                aspect = img_height / img_width

                            # Scale to fit
                            if img_width > max_width:
                                img_width = max_width
                                img_height = img_width * aspect

                            if img_height > max_height:
                                img_height = max_height
                                img_width = img_height / aspect

                            story.append(Image(str(file_path), width=img_width, height=img_height))

                    except Exception as e:
                        import logging
                        logging.error(f"Failed to add attachment {file_path}: {e}")
                        story.append(Paragraph(f"<i>Kunne ikke vise vedlegg: {e}</i>", normal_style))

    # Build PDF
    logger.info(f"Building PDF report: {output_path}")
    doc.build(story)
    logger.info(f"PDF generated successfully: {output_path}")

    # Clean up temp files AFTER PDF is built
    import os
    for temp_file in temp_files_to_cleanup:
        try:
            if os.path.exists(temp_file):
                os.unlink(temp_file)
        except Exception as e:
            import logging
            logging.warning(f"Failed to cleanup temp file {temp_file}: {e}")

    return output_path


@tool
def export_json(
    receipts: list[dict] = None,
    travel_data: dict = None,
    metadata: dict = None,
    output_path: str = "reiseregning.json",
) -> str:
    """
    Export expense report data as structured JSON using strict Pydantic validation.

    Logger note: Creates type-safe JSON export.

    Creates a TYPE-SAFE JSON file with all expense data for further processing,
    integration with accounting systems, or data analysis.

    Uses Pydantic models (ExpenseReportExport) to ensure:
    - Consistent schema across all exports
    - Type validation and coercion
    - Required fields enforcement
    - Default values for optional fields

    Args:
        receipts: List of receipt dicts with all parsed data
        travel_data: Travel information dict
        metadata: User metadata (navn)
        output_path: Output file path (default: "reiseregning.json")

    Returns:
        Path to generated JSON file

    Example:
        export_json(receipts, travel_data, metadata)
        → "reiseregning.json"
    """
    from datetime import datetime

    # Handle None defaults
    if receipts is None:
        receipts = []
    if travel_data is None:
        travel_data = {}
    if metadata is None:
        metadata = {}

    # Convert receipts to strict ReceiptExport models
    receipt_exports = []
    for r in receipts:
        # Ensure required fields exist (with defaults if missing)
        receipt_exports.append(
            ReceiptExport(
                merchant=r.get("merchant", "Unknown"),
                date=r.get("date", datetime.now().strftime("%Y-%m-%d")),
                payment_date=r.get("payment_date"),
                end_date=r.get("end_date"),
                total=r.get("total", 0.0),
                currency=r.get("currency", "NOK"),
                converted_amount=r.get("converted_amount"),
                rate=r.get("rate"),
                category=r.get("category"),
                notes=r.get("notes"),
            )
        )

    # Create employee metadata with strict schema
    employee = EmployeeMetadata(
        navn=metadata.get("navn", "Unknown"),
        email=metadata.get("email"),
        department=metadata.get("department"),
    )

    # Create report metadata
    report_metadata = ReportMetadata(
        generated_at=datetime.now().isoformat(),
        generated_by="Reiseregning Agent",
        version="1.0",
        employee=employee,
    )

    # Create travel export with strict schema
    # Calculate km allowance if car was driven
    km_allowance = None
    km_rate = None
    if travel_data.get("drove_car") and travel_data.get("km"):
        km = travel_data.get("km", 0)
        km_rate = 4.70  # 2025 rate
        km_allowance = km * km_rate

    travel_export = TravelExport(
        purpose=travel_data.get("purpose", "Not specified"),
        destination=travel_data.get("destination", "Not specified"),
        start_date=travel_data.get("start_date"),
        end_date=travel_data.get("end_date"),
        duration_days=travel_data.get("duration_days"),
        transport_methods=travel_data.get("transport_methods"),
        drove_car=travel_data.get("drove_car"),
        km=travel_data.get("km"),
        km_rate=km_rate,
        km_allowance=km_allowance,
        toll_amount=travel_data.get("toll_amount"),
        start_location=travel_data.get("start_location"),
        end_location=travel_data.get("end_location"),
        has_daily_allowance=travel_data.get("has_daily_allowance"),
        notes=travel_data.get("notes"),
    )

    # Create summary - include km allowance in total
    receipts_total = round(
        sum(r.get("converted_amount", r.get("total", 0)) for r in receipts), 2
    )
    total_with_km = receipts_total + (km_allowance if km_allowance else 0.0)
    total_with_toll = total_with_km + (travel_data.get("toll_amount", 0) or 0.0)

    summary = ReportSummary(
        total_receipts=len(receipts),
        total_amount_nok=round(total_with_toll, 2),
        currencies_used=sorted(list(set(r.get("currency", "NOK") for r in receipts))),
    )

    # Build complete export using Pydantic model
    export_data = ExpenseReportExport(
        metadata=report_metadata,
        travel=travel_export,
        receipts=receipt_exports,
        summary=summary,
    )

    # Write to file using Pydantic's model_dump_json for guaranteed valid JSON
    # exclude_none=True removes null fields for cleaner output
    logger.info(f"Exporting JSON to: {output_path}")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(export_data.model_dump_json(indent=2, exclude_none=True))
    logger.info(f"JSON exported successfully: {output_path}")

    return output_path


@tool
def generate_report_preview(
    receipts: list[dict], travel_data: dict, metadata: dict
) -> dict:
    """
    Generate markdown preview of expense report for user approval.

    This generates ONLY the markdown report so user can review before final PDF/JSON generation.
    The report is automatically reviewed for quality.

    USE THIS BEFORE finalize_pdf_and_json to let user approve the report first!

    Args:
        receipts: List of validated receipts with converted amounts
        travel_data: Complete travel information (purpose, destination, transport, etc.)
        metadata: User metadata (navn)

    Returns:
        Dict with:
        - status: "ready_for_approval" or "needs_improvement"
        - report_md: Markdown report text
        - feedback: Review feedback (what's good or what needs fixing)

    Example:
        result = generate_report_preview(receipts, travel_data, metadata)
        → {
            "status": "ready_for_approval",
            "report_md": "# Reiseregning\n\n...",
            "feedback": "Rapporten ser komplett ut"
          }
    """
    # Step 1: Generate markdown report
    report_md = generate_report.invoke(
        {"receipts": receipts, "travel_data": travel_data, "metadata": metadata}
    )

    # Step 2: Review report quality
    review = review_report.invoke({"report_markdown": report_md})

    if review["status"] != "approved":
        return {
            "status": "needs_improvement",
            "report_md": report_md,
            "feedback": review["feedback"],
        }

    return {
        "status": "ready_for_approval",
        "report_md": report_md,
        "feedback": review["feedback"],
    }


@tool
def finalize_pdf_and_json(
    receipts: list[dict], travel_data: dict, metadata: dict
) -> dict:
    """
    Generate final PDF and JSON files from approved expense report data.

    ONLY call this AFTER user has approved the markdown preview from generate_report_preview!

    Logger note: Final step - generates PDF and JSON files.

    Generates:
    - PDF file (reiseregning.pdf) - saved in thread-specific folder
    - JSON file (reiseregning.json) - saved in thread-specific folder

    Args:
        receipts: List of validated receipts with converted amounts
        travel_data: Complete travel information (purpose, destination, transport, etc.)
        metadata: User metadata (navn, thread_id)

    Returns:
        Dict with:
        - status: "success"
        - pdf_url: Download URL for PDF
        - json_url: Download URL for JSON
        - report_md: The markdown report (for reference)

    Example:
        finalize_pdf_and_json(receipts, travel_data, metadata)
        → {
            "status": "success",
            "pdf_url": "/files/abc123/outputs/reiseregning.pdf",
            "json_url": "/files/abc123/outputs/reiseregning.json",
            "report_md": "# Reiseregning..."
          }
    """
    import os
    from pathlib import Path

    # Get thread_id from metadata (fallback to "default" if not provided)
    thread_id = metadata.get("thread_id", "default")
    logger.info(f"Finalizing PDF and JSON for thread: {thread_id}")

    # Create output directory structure: files/{thread_id}/outputs/
    output_dir = Path("../files") / thread_id / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    logger.debug(f"Output directory: {output_dir}")

    # Define output paths
    pdf_filename = "reiseregning.pdf"
    json_filename = "reiseregning.json"
    pdf_path = str(output_dir / pdf_filename)
    json_path = str(output_dir / json_filename)

    # Generate markdown (same as preview, but this is the final version)
    report_md = generate_report.invoke(
        {"receipts": receipts, "travel_data": travel_data, "metadata": metadata}
    )

    # Generate PDF with custom output path
    generate_pdf.invoke(
        {
            "report_markdown": report_md,
            "receipts": receipts,
            "travel_data": travel_data,
            "metadata": metadata,
            "output_path": pdf_path,
            "thread_id": thread_id,
        }
    )

    # Generate JSON with custom output path
    export_json.invoke(
        {"receipts": receipts, "travel_data": travel_data, "metadata": metadata, "output_path": json_path}
    )

    # Return download URLs instead of file paths
    pdf_url = f"/files/{thread_id}/outputs/{pdf_filename}"
    json_url = f"/files/{thread_id}/outputs/{json_filename}"

    logger.info(f"Report finalized successfully - PDF: {pdf_url}, JSON: {json_url}")

    return {
        "status": "success",
        "report_md": report_md,
        "pdf_url": pdf_url,
        "json_url": json_url,
    }


@tool
def review_report(report_markdown: str) -> dict:
    """
    Review generated expense report for quality and completeness.

    Critical self-review before sending to user. Checks:
    - All required Norwegian tax (Skatteetaten) fields present
    - Report is clear and professional
    - No missing or inconsistent information
    - Calculations look correct

    Args:
        report_markdown: The generated markdown report

    Returns:
        {
            "status": "approved" or "needs_improvement",
            "feedback": "Detailed feedback on what's missing or wrong"
        }

    Example:
        review_report("# Reiseregning\\n\\n...")
        → {"status": "approved", "feedback": "Rapporten ser komplett og profesjonell ut"}
    """
    from langchain_openai import ChatOpenAI
    from pydantic import BaseModel, Field

    class ReportReview(BaseModel):
        """Review result for expense report"""

        status: str = Field(
            ...,
            description="'approved' if report is good, 'needs_improvement' if issues found",
        )
        feedback: str = Field(
            ...,
            description="Detailed feedback. If approved: brief confirmation. If needs_improvement: specific issues to fix",
        )

    llm = ChatOpenAI(
        model="gpt-4o", temperature=0.3
    )  # Low temp for consistent validation
    structured_llm = llm.with_structured_output(ReportReview)

    prompt = f"""Du er en kritisk revisor for norske reiseregninger (expense reports).

VIKTIG: Vær kritisk men ikke for streng. Dette er en self-review for å fange åpenbare feil.

Sjekk at rapporten har:

OBLIGATORISK (Skatteetaten-krav):
✓ Navn på den reisende
✓ Formål med reisen (må være arbeidsrelatert, ikke personlig)
✓ Destinasjon (hvor reisen gikk)
✓ Dato(er) for reisen eller utlegg

ØNSKET (bør være med):
✓ Transport-detaljer
✓ Kvitteringer med dato, beløp, leverandør (hvis utlegg finnes)
✓ Valutakonvertering hvis utenlandsk valuta
✓ Totalt beløp til utbetaling

GODTA DISSE SCENARIOENE:
✓ "Ingen utlegg registrert" (OK hvis kombinert privat/firmabetalt)
✓ Kun kjøregodtgjørelse uten andre utlegg
✓ Dagstur uten diettsatser (OK)

IKKE GODTA:
✗ Manglende formål eller destinasjon
✗ Manglende navn
✗ Personlig formål (ferie, besøke venner)
✗ Utenlandsk valuta uten konvertering til NOK
✗ Missing dates på kvitteringer med utenlandsk valuta

Her er rapporten:

{report_markdown}

Vurder: Er denne klar til å sendes til bruker?
- Hvis JA → status: "approved", feedback: kort bekreftelse
- Hvis NEI → status: "needs_improvement", feedback: spesifikke issues som må fikses
"""

    result = structured_llm.invoke(prompt)

    return {"status": result.status, "feedback": result.feedback}
