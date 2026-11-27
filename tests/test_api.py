"""
Integration tests for LabPulse Voice FastAPI endpoints.
"""

import sys
import os
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "backend"))

from main import app
from db import init_db, clear_all_data


@pytest.fixture(autouse=True)
def clean_database():
    """Ensure clean database before running API tests."""
    test_db = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "labpulse.db")
    init_db(test_db)
    clear_all_data(test_db)
    yield
    clear_all_data(test_db)


@pytest.fixture
def client():
    return TestClient(app)


def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["port"] == 3000
    assert data["zero_keys_mode"] is True
    assert data["sample_count"] == 0


def test_engines_endpoint(client):
    res = client.get("/api/engines")
    assert res.status_code == 200
    data = res.json()
    assert data["default"] == "local"
    assert any(e["id"] == "local" and e["available"] is True for e in data["engines"])


def test_parse_endpoint(client):
    req_data = {
        "text": "Sample two zero four CBC EDTA tube collected Priya Sharma phone 9876543210",
        "confidence": 0.96
    }
    res = client.post("/api/parse", json=req_data)
    assert res.status_code == 200
    data = res.json()
    parsed = data["parsed"]
    assert parsed["sample_id"] == "SMP-204"
    assert parsed["test_panel"] == "CBC"
    assert parsed["tube_type"] == "EDTA"
    assert parsed["status"] == "Collected"
    assert parsed["patient_name"] == "Priya Sharma"
    assert len(data["rules"]) == 0  # Clean entry, no amber flags


def test_parse_endpoint_with_rule_warnings(client):
    # Utterance marked rejected without a reason
    req_data = {
        "text": "Sample 105 CBC rejected",
        "confidence": 0.88
    }
    res = client.post("/api/parse", json=req_data)
    assert res.status_code == 200
    data = res.json()
    rule_codes = [r["code"] for r in data["rules"]]
    assert "MISSING_REJECTION_REASON" in rule_codes


def test_confirm_entry_and_audit_trail(client):
    payload = {
        "sample_id": "SMP-204",
        "patient_name": "Priya Sharma",
        "patient_phone": "9876543210",
        "test_panel": "CBC",
        "tube_type": "EDTA",
        "tube_inferred": False,
        "status": "Collected",
        "rejection_reason": None,
        "notes": "Fast collection",
        "raw_transcript": "Sample two zero four CBC EDTA tube collected",
        "parsed_payload": {
            "sample_id": "SMP-204",
            "test_panel": "CBC",
            "tube_type": "EDTA",
            "status": "Collected"
        }
    }

    res = client.post("/api/confirm", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["sample"]["sample_id"] == "SMP-204"
    assert data["metrics"]["total"] == 1
    assert data["metrics"]["collected"] == 1

    # Check ledger
    samples_res = client.get("/api/samples")
    assert samples_res.status_code == 200
    samples_data = samples_res.json()
    assert len(samples_data["samples"]) == 1

    # Check audit log
    audit_res = client.get("/api/audit-logs")
    assert audit_res.status_code == 200
    audit_data = audit_res.json()
    assert len(audit_data["logs"]) >= 1


def test_recollection_flow(client):
    # Save a rejected sample
    payload = {
        "sample_id": "SMP-808",
        "patient_name": "Amit Patel",
        "patient_phone": "9823456789",
        "test_panel": "Lipid Profile",
        "tube_type": "Serum",
        "tube_inferred": False,
        "status": "Rejected",
        "rejection_reason": "Lipemic",
        "notes": "Turbid serum",
        "raw_transcript": "Sample 808 Lipid Profile rejected lipemic",
        "parsed_payload": {}
    }
    client.post("/api/confirm", json=payload)

    # Check recollection queue
    rec_res = client.get("/api/recollection-queue")
    assert rec_res.status_code == 200
    rec_data = rec_res.json()
    assert rec_data["count"] == 1
    item = rec_data["queue"][0]
    assert item["sample_id"] == "SMP-808"
    assert "Amit Patel" in item["whatsapp_message"]
    assert "Lipemic" in item["rejection_reason"]
