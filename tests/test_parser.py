"""
Unit tests for deterministic clinical parser & number normalization.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "backend"))

from parser import (
    normalize_spoken_numbers_in_text,
    extract_sample_id,
    extract_test_panel,
    extract_tube_type,
    extract_status,
    extract_rejection_reason,
    parse_clinical_utterance
)


def test_spoken_number_normalization_english():
    text = "sample two zero four cbc collected"
    norm = normalize_spoken_numbers_in_text(text)
    assert "204" in norm

    text_multiplier = "vial double four five edta"
    norm_mult = normalize_spoken_numbers_in_text(text_multiplier)
    assert "445" in norm_mult


def test_spoken_number_normalization_hinglish():
    text = "sample char sau do lipid profile"
    norm = normalize_spoken_numbers_in_text(text)
    assert "402" in norm

    text_digits = "vial ek do teen collected"
    norm_digits = normalize_spoken_numbers_in_text(text_digits)
    assert "123" in norm_digits


def test_extract_sample_id():
    assert extract_sample_id("Sample two zero four CBC collected") == "SMP-204"
    assert extract_sample_id("Vial 105 rejected hemolysis") == "SMP-105"
    assert extract_sample_id("sample id 512 received") == "SMP-512"
    assert extract_sample_id("SMP-999 valid") == "SMP-999"


def test_extract_test_panel():
    assert extract_test_panel("Sample 204 complete blood count") == "CBC"
    assert extract_test_panel("Vial 105 hba1c lavender") == "HbA1c"
    assert extract_test_panel("Sample 303 fasting blood sugar grey top") == "Fasting Blood Sugar"
    assert extract_test_panel("Vial 401 lipid profile serum") == "Lipid Profile"
    assert extract_test_panel("Sample 502 thyroid panel") == "Thyroid Panel"
    assert extract_test_panel("Vial 601 liver function test") == "LFT"
    assert extract_test_panel("Vial 702 kidney function test") == "KFT"
    assert extract_test_panel("Sample 805 urine routine examination") == "Urine Routine"


def test_extract_tube_type_and_auto_inference():
    # Explicit tube spoken
    tube, inferred = extract_tube_type("Sample 204 CBC lavender tube", test_panel="CBC")
    assert tube == "EDTA"
    assert inferred is False

    tube, inferred = extract_tube_type("Sample 305 fasting sugar grey top", test_panel="Fasting Blood Sugar")
    assert tube == "Fluoride"
    assert inferred is False

    # Auto-inferred tube when tube is omitted
    tube_inf, inferred_flag = extract_tube_type("Sample 204 CBC collected", test_panel="CBC")
    assert tube_inf == "EDTA"
    assert inferred_flag is True

    tube_inf2, inferred_flag2 = extract_tube_type("Sample 301 fasting blood sugar received", test_panel="Fasting Blood Sugar")
    assert tube_inf2 == "Fluoride"
    assert inferred_flag2 is True

    tube_inf3, inferred_flag3 = extract_tube_type("Sample 801 urine routine received", test_panel="Urine Routine")
    assert tube_inf3 == "Urine Cup"
    assert inferred_flag3 is True


def test_extract_status_and_rejection_reasons():
    assert extract_status("Sample 204 collected ok") == "Collected"
    assert extract_status("Vial 105 rejected hemolysis") == "Rejected"
    assert extract_status("Vial 300 dispatched to reference lab") == "Dispatched"

    # Rejection reasons
    assert extract_rejection_reason("rejected hemolysis broken rbc", "Rejected") == "Hemolysis"
    assert extract_rejection_reason("rejected microclots formed", "Rejected") == "Clotted"
    assert extract_rejection_reason("rejected insufficient volume", "Rejected") == "Short Draw"
    assert extract_rejection_reason("rejected cloudy milky serum", "Rejected") == "Lipemic"
    assert extract_rejection_reason("rejected non-fasting sample", "Rejected") == "Fasting Missing"
    assert extract_rejection_reason("rejected missing label barcode missing", "Rejected") == "Unlabeled"


def test_full_clinical_utterance_parser():
    transcript = "Sample two zero four CBC EDTA tube collected Priya Sharma phone 9876543210"
    parsed = parse_clinical_utterance(transcript, confidence=0.95)
    assert parsed["sample_id"] == "SMP-204"
    assert parsed["test_panel"] == "CBC"
    assert parsed["tube_type"] == "EDTA"
    assert parsed["tube_inferred"] is False
    assert parsed["status"] == "Collected"
    assert parsed["patient_name"] == "Priya Sharma"
    assert parsed["patient_phone"] == "9876543210"
    assert parsed["confidence"] == 0.95
