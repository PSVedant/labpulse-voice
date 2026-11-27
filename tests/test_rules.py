"""
Unit tests for deterministic clinical rule engine flags.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "backend"))

from rules import evaluate_rules


def test_missing_sample_id_rule():
    payload = {
        "sample_id": None,
        "test_panel": "CBC",
        "tube_type": "EDTA",
        "status": "Collected",
        "confidence": 0.95
    }
    flags = evaluate_rules(payload)
    codes = [f["code"] for f in flags]
    assert "MISSING_SAMPLE_ID" in codes
    assert any(f["level"] == "AMBER" for f in flags if f["code"] == "MISSING_SAMPLE_ID")


def test_rejected_without_reason_rule():
    payload = {
        "sample_id": "SMP-105",
        "test_panel": "CBC",
        "tube_type": "EDTA",
        "status": "Rejected",
        "rejection_reason": None,
        "confidence": 0.95
    }
    flags = evaluate_rules(payload)
    codes = [f["code"] for f in flags]
    assert "MISSING_REJECTION_REASON" in codes


def test_conflicting_status_rule():
    payload = {
        "sample_id": "SMP-204",
        "test_panel": "CBC",
        "tube_type": "EDTA",
        "status": "Rejected",
        "rejection_reason": "Hemolysis",
        "confidence": 0.95
    }
    existing_sample = {
        "sample_id": "SMP-204",
        "status": "Collected"
    }
    flags = evaluate_rules(payload, existing_sample=existing_sample)
    codes = [f["code"] for f in flags]
    assert "CONFLICTING_STATUS" in codes


def test_inferred_tube_type_rule():
    payload = {
        "sample_id": "SMP-303",
        "test_panel": "Fasting Blood Sugar",
        "tube_type": "Fluoride",
        "tube_inferred": True,
        "status": "Collected",
        "confidence": 0.95
    }
    flags = evaluate_rules(payload)
    codes = [f["code"] for f in flags]
    assert "INFERRED_TUBE_TYPE" in codes


def test_low_confidence_rule():
    payload = {
        "sample_id": "SMP-501",
        "test_panel": "CBC",
        "tube_type": "EDTA",
        "status": "Collected",
        "confidence": 0.52
    }
    flags = evaluate_rules(payload)
    codes = [f["code"] for f in flags]
    assert "LOW_AUDIO_CONFIDENCE" in codes


def test_specimen_mismatch_rule():
    payload = {
        "sample_id": "SMP-909",
        "test_panel": "CBC",
        "tube_type": "Urine Cup",  # Inappropriate tube for CBC
        "tube_inferred": False,
        "status": "Collected",
        "confidence": 0.95
    }
    flags = evaluate_rules(payload)
    codes = [f["code"] for f in flags]
    assert "SPECIMEN_MISMATCH" in codes
