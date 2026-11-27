"""
Unit tests for SQLite database persistence, zero-seed verification,
recollection queue with WhatsApp generation, and append-only audit log.
"""

import sys
import os
import tempfile
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "backend"))

from db import (
    init_db,
    get_sample_by_id,
    list_samples,
    get_ledger_metrics,
    save_or_update_sample,
    record_audit_log,
    list_audit_logs,
    get_recollection_queue,
    generate_whatsapp_recall_message
)


@pytest.fixture
def temp_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    init_db(path)
    yield path
    if os.path.exists(path):
        os.remove(path)


def test_zero_seed_on_startup(temp_db):
    """Verify that newly initialized database starts with exactly 0 rows."""
    samples = list_samples(db_path=temp_db)
    assert len(samples) == 0

    metrics = get_ledger_metrics(db_path=temp_db)
    assert metrics["total"] == 0
    assert metrics["collected"] == 0
    assert metrics["rejected"] == 0
    assert metrics["dispatched"] == 0

    audit_logs = list_audit_logs(db_path=temp_db)
    assert len(audit_logs) == 0


def test_save_and_update_sample(temp_db):
    sample_data = {
        "sample_id": "SMP-204",
        "patient_name": "Priya Sharma",
        "patient_phone": "9876543210",
        "test_panel": "CBC",
        "tube_type": "EDTA",
        "tube_inferred": False,
        "status": "Collected",
        "rejection_reason": None,
        "notes": "Clear draw"
    }

    saved = save_or_update_sample(sample_data, db_path=temp_db)
    assert saved["sample_id"] == "SMP-204"
    assert saved["status"] == "Collected"

    metrics = get_ledger_metrics(db_path=temp_db)
    assert metrics["total"] == 1
    assert metrics["collected"] == 1

    # Update status to Dispatched
    sample_data["status"] = "Dispatched"
    updated = save_or_update_sample(sample_data, db_path=temp_db)
    assert updated["status"] == "Dispatched"

    metrics_after = get_ledger_metrics(db_path=temp_db)
    assert metrics_after["total"] == 1
    assert metrics_after["collected"] == 0
    assert metrics_after["dispatched"] == 1


def test_recollection_queue_and_whatsapp_message(temp_db):
    sample_data = {
        "sample_id": "SMP-105",
        "patient_name": "Rahul Verma",
        "patient_phone": "9812345678",
        "test_panel": "CBC",
        "tube_type": "EDTA",
        "tube_inferred": False,
        "status": "Rejected",
        "rejection_reason": "Hemolysis",
        "notes": "Vial lysed"
    }
    save_or_update_sample(sample_data, db_path=temp_db)

    queue = get_recollection_queue(db_path=temp_db)
    assert len(queue) == 1
    item = queue[0]
    assert item["sample_id"] == "SMP-105"
    assert item["rejection_reason"] == "Hemolysis"
    assert "whatsapp_message" in item
    assert "Rahul Verma" in item["whatsapp_message"]
    assert "SMP-105" in item["whatsapp_message"]
    assert "hemolysis" in item["whatsapp_message"].lower()


def test_append_only_audit_log(temp_db):
    parsed_payload = {
        "sample_id": "SMP-204",
        "test_panel": "CBC",
        "status": "Collected"
    }
    confirmed_payload = {
        "sample_id": "SMP-204",
        "test_panel": "CBC",
        "status": "Rejected",
        "rejection_reason": "Clotted"
    }
    edits_made = [
        {"field": "status", "parsed_value": "Collected", "confirmed_value": "Rejected"},
        {"field": "rejection_reason", "parsed_value": None, "confirmed_value": "Clotted"}
    ]

    log_entry = record_audit_log(
        sample_id="SMP-204",
        raw_transcript="sample two zero four cbc collected",
        parsed_payload=parsed_payload,
        confirmed_payload=confirmed_payload,
        edits_made=edits_made,
        db_path=temp_db
    )

    assert log_entry["sample_id"] == "SMP-204"
    logs = list_audit_logs(sample_id="SMP-204", db_path=temp_db)
    assert len(logs) == 1
    assert logs[0]["raw_transcript"] == "sample two zero four cbc collected"
    assert len(logs[0]["edits_made"]) == 2
