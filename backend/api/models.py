"""Pydantic models for API request/response"""

from pydantic import BaseModel
from typing import Optional


class CreateRunRequest(BaseModel):
    """Request to create new agent run"""

    raw_text: str  # Receipt text
    metadata: dict = {}  # User metadata (navn, sted, etc.)


class CreateRunResponse(BaseModel):
    """Response from creating new run"""

    run_id: str
    status: str  # "running" | "waiting_user" | "done"


class GetStatusResponse(BaseModel):
    """Response from getting run status"""

    run_id: str
    status: str
    messages: list[dict] = []
    interrupt: dict | None = None  # Present if status="waiting_user"
    report_md: str | None = None  # Present if status="done"


class SubmitAnswerRequest(BaseModel):
    """Request to submit answer to interrupted agent"""

    answer: str


class SubmitAnswerResponse(BaseModel):
    """Response from submitting answer"""

    status: str
    messages: list[dict] = []
    interrupt: dict | None = None
    report_md: str | None = None


class StreamRunRequest(BaseModel):
    """Request to start streaming agent run"""

    message: str  # User message
    navn: str  # User name
    thread_id: Optional[str] = None  # Optional thread ID for conversation continuity


class StreamAnswerRequest(BaseModel):
    """Request to stream answer continuation"""

    answer: str  # User's answer to interrupt
