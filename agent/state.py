"""State models for the expense agent"""
from pydantic import BaseModel


class Receipt(BaseModel):
    """Parsed receipt data"""
    merchant: str | None = None
    date: str | None = None  # ISO format: YYYY-MM-DD
    total: float | None = None
    currency: str | None = None  # ISO 4217: "NOK", "EUR", etc.
    confidence: float = 0.0  # 0-1, parsing confidence


class TravelData(BaseModel):
    """Travel-related data"""
    drove_car: bool = False
    km: float | None = None
    start_location: str | None = None
    end_location: str | None = None


class AgentState(BaseModel):
    """State maintained by the agent across conversation turns"""
    run_id: str
    messages: list[dict] = []  # Conversation history
    receipts: list[Receipt] = []  # Parsed receipts
    travel: TravelData = TravelData()
    metadata: dict = {}  # User metadata (navn, sted, etc.)
    report_md: str | None = None  # Final markdown report
