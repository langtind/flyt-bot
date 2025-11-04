import pytest
from api.models import (
    CreateRunRequest,
    CreateRunResponse,
    GetStatusResponse,
    SubmitAnswerRequest,
    SubmitAnswerResponse
)


def test_create_run_request():
    """Test CreateRunRequest validation"""
    req = CreateRunRequest(
        raw_text="Receipt text",
        metadata={"navn": "Test"}
    )

    assert req.raw_text == "Receipt text"
    assert req.metadata["navn"] == "Test"


def test_create_run_response():
    """Test CreateRunResponse structure"""
    resp = CreateRunResponse(
        run_id="test-123",
        status="running"
    )

    assert resp.run_id == "test-123"
    assert resp.status == "running"


def test_get_status_response_with_interrupt():
    """Test GetStatusResponse with interrupt"""
    resp = GetStatusResponse(
        run_id="test-123",
        status="waiting_user",
        messages=[{"role": "user", "content": "test"}],
        interrupt={"question": "What date?"}
    )

    assert resp.status == "waiting_user"
    assert resp.interrupt is not None
    assert resp.interrupt["question"] == "What date?"


def test_submit_answer_request():
    """Test SubmitAnswerRequest"""
    req = SubmitAnswerRequest(answer="2025-01-04")

    assert req.answer == "2025-01-04"
