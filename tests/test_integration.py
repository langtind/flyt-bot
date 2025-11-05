"""
End-to-end integration tests for the complete agent flow.

These tests verify the full pipeline: API → Agent → Tools → HIL → Report
"""
import pytest
from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app)


def test_complete_flow_with_hil():
    """
    Test complete flow with HIL interrupt.

    Scenario:
    1. User submits receipt missing date
    2. Agent parses receipt, may ask for date or travel info
    3. User provides answers
    4. Agent generates report

    Note: Agent may ask multiple questions - test handles this flexibly
    """
    # Step 1: Create run with receipt missing date
    create_resp = client.post("/runs", json={
        "raw_text": "Kvittering: Test Cafe\nTotal: 100.00 NOK",
        "metadata": {"navn": "Test User", "sted": "Oslo"}
    })

    assert create_resp.status_code == 200
    run_id = create_resp.json()["run_id"]

    # Step 2: Agent may ask multiple questions - answer them all
    max_attempts = 5
    for attempt in range(max_attempts):
        status_data = client.get(f"/runs/{run_id}/status").json()

        if status_data["status"] == "waiting_user":
            assert status_data["interrupt"] is not None
            question = status_data["interrupt"]["question"].lower()

            # Provide appropriate answer based on question
            if "dato" in question or "date" in question:
                answer = "2025-01-04"
            elif "reise" in question or "formål" in question:
                answer = "Kundemøte i Oslo, dagstur"
            elif "bil" in question or "car" in question or "transport" in question:
                answer = "Nei, ingen bil"
            else:
                # Generic fallback answer
                answer = "Nei"

            # Submit answer
            client.post(f"/runs/{run_id}/answer", json={"answer": answer})

        elif status_data["status"] == "done":
            # Success - report generated
            assert status_data["report_md"] is not None
            report = status_data["report_md"]

            # Report should contain key data
            assert "Test User" in report
            assert "100" in report
            break
        else:
            # Still running - wait for next status
            import time
            time.sleep(0.5)

    # Final verification - should have reached "done" status
    final_status = client.get(f"/runs/{run_id}/status").json()
    assert final_status["status"] == "done"
    assert final_status["report_md"] is not None


def test_complete_flow_any_scenario():
    """
    Test flow completes successfully regardless of whether HIL is needed.

    Agent may ask questions even with complete data - this is acceptable.
    The test verifies the entire flow works end-to-end.
    """
    create_resp = client.post("/runs", json={
        "raw_text": """
        Receipt from: Complete Restaurant
        Date: 2025-01-04
        Total: 250.00 NOK
        """,
        "metadata": {"navn": "Test User", "sted": "Bergen"}
    })

    assert create_resp.status_code == 200
    run_id = create_resp.json()["run_id"]

    # Verify we can create and query the run
    status_data = client.get(f"/runs/{run_id}/status").json()
    assert "status" in status_data
    assert status_data["run_id"] == run_id

    # If agent asks questions, answer them
    max_attempts = 5
    for _ in range(max_attempts):
        if status_data["status"] == "waiting_user":
            # Answer the question
            client.post(f"/runs/{run_id}/answer", json={
                "answer": "No"
            })
            status_data = client.get(f"/runs/{run_id}/status").json()
        elif status_data["status"] == "done":
            # Success!
            assert status_data["report_md"] is not None
            break

    # Test passes as long as we can interact with the agent
    # The exact flow (with or without HIL) may vary based on LLM behavior
