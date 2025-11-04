import pytest
from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app)


def test_create_run():
    """Test creating new agent run"""
    response = client.post("/runs", json={
        "raw_text": "Test receipt: 100 NOK",
        "metadata": {"navn": "Test User", "sted": "Oslo"}
    })

    assert response.status_code == 200
    data = response.json()
    assert "run_id" in data
    assert data["status"] in ["running", "waiting_user", "done"]


def test_get_status():
    """Test getting run status"""
    # First create a run - currency missing, agent should assume NOK
    create_resp = client.post("/runs", json={
        "raw_text": "Kvittering: Test Cafe\nDato: 2025-01-04\nBeløp: 100",
        "metadata": {"navn": "Test", "sted": "Oslo"}
    })
    run_id = create_resp.json()["run_id"]

    # Then get status
    response = client.get(f"/runs/{run_id}/status")

    assert response.status_code == 200
    data = response.json()
    assert data["run_id"] == run_id
    assert "status" in data


def test_submit_answer():
    """Test submitting answer to interrupted run"""
    # Create run that will likely interrupt
    create_resp = client.post("/runs", json={
        "raw_text": "Lunch: 50 EUR",  # Missing date
        "metadata": {"navn": "Test", "sted": "Oslo"}
    })
    run_id = create_resp.json()["run_id"]

    # Check status
    status_resp = client.get(f"/runs/{run_id}/status")
    status_data = status_resp.json()

    # If interrupted, submit answer
    if status_data["status"] == "waiting_user":
        response = client.post(f"/runs/{run_id}/answer", json={
            "answer": "2025-01-04"
        })

        assert response.status_code == 200
        data = response.json()
        assert "status" in data
