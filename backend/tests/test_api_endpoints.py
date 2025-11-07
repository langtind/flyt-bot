import pytest
from fastapi.testclient import TestClient
from api.main import app
from io import BytesIO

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


def test_upload_multiple_receipts():
    """Test uploading multiple receipts - all treated equally"""
    # Create two receipt files
    receipt1 = BytesIO(b"Receipt 1: Coffee 50 NOK")
    receipt2 = BytesIO(b"Receipt 2: Lunch 150 NOK")

    response = client.post(
        "/upload",
        files=[
            ("receipts", ("receipt1.txt", receipt1, "text/plain")),
            ("receipts", ("receipt2.txt", receipt2, "text/plain"))
        ],
        data={"navn": "Test User"}
    )

    assert response.status_code == 200
    data = response.json()
    assert "run_id" in data
    assert data["status"] in ["running", "waiting_user", "done"]


def test_upload_single_receipt():
    """Test uploading single receipt still works"""
    receipt = BytesIO(b"Receipt: Dinner 200 NOK")

    response = client.post(
        "/upload",
        files=[("receipts", ("receipt.txt", receipt, "text/plain"))],
        data={"navn": "Test User"}
    )

    assert response.status_code == 200
    data = response.json()
    assert "run_id" in data


def test_upload_no_receipts():
    """Test uploading with no receipts fails validation"""
    response = client.post(
        "/upload",
        data={"navn": "Test User"}
    )

    assert response.status_code == 422  # Validation error
