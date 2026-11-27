"""
LabPulse Voice - Deterministic Clinical Rule Engine
Evaluates extracted entities and database state to flag clinical compliance issues,
missing mandatory fields, status conflicts, and audio confidence warnings.
"""

from typing import Dict, Any, List, Optional

# Standard specimen appropriateness guidelines
RECOMMENDED_TUBES = {
    "CBC": ["EDTA"],
    "HbA1c": ["EDTA"],
    "Fasting Blood Sugar": ["Fluoride"],
    "Lipid Profile": ["Serum"],
    "Thyroid Panel": ["Serum"],
    "LFT": ["Serum"],
    "KFT": ["Serum"],
    "Urine Routine": ["Urine Cup"]
}

CONFIDENCE_THRESHOLD = 0.65


def evaluate_rules(parsed_data: Dict[str, Any], existing_sample: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """
    Evaluates clinical and operational rules against the parsed payload.
    Returns a list of structured warning / alert dicts:
    [
        {
            "field": str,
            "level": "AMBER" | "RED" | "INFO",
            "code": str,
            "message": str
        }
    ]
    """
    flags: List[Dict[str, Any]] = []

    sample_id = parsed_data.get("sample_id")
    test_panel = parsed_data.get("test_panel")
    tube_type = parsed_data.get("tube_type")
    tube_inferred = parsed_data.get("tube_inferred", False)
    status = parsed_data.get("status", "Collected")
    rejection_reason = parsed_data.get("rejection_reason")
    confidence = parsed_data.get("confidence", 1.0)

    # 1. Sample ID Missing Rule
    if not sample_id:
        flags.append({
            "field": "sample_id",
            "level": "AMBER",
            "code": "MISSING_SAMPLE_ID",
            "message": "Sample ID could not be detected. Please manually enter or re-speak the vial/barcode number."
        })

    # 2. Existing Sample Conflict Rule
    if sample_id and existing_sample:
        existing_status = existing_sample.get("status")
        if existing_status and existing_status != status:
            flags.append({
                "field": "status",
                "level": "AMBER",
                "code": "CONFLICTING_STATUS",
                "message": f"Sample {sample_id} already exists in database with status '{existing_status}'. Confirming will update status to '{status}'."
            })

    # 3. Rejected Status without Rejection Reason Rule
    if status == "Rejected" and not rejection_reason:
        flags.append({
            "field": "rejection_reason",
            "level": "AMBER",
            "code": "MISSING_REJECTION_REASON",
            "message": "Sample is marked 'Rejected' but no rejection reason was detected. Please select Hemolysis, Clotted, Short Draw, Lipemic, Fasting Missing, or Unlabeled."
        })

    # 4. Auto-inferred Tube Type Rule
    if tube_inferred and tube_type:
        flags.append({
            "field": "tube_type",
            "level": "AMBER",
            "code": "INFERRED_TUBE_TYPE",
            "message": f"Tube type '{tube_type}' was auto-inferred from test '{test_panel}'. Please verify physical tube cap color."
        })

    # 5. Missing Test Panel Rule
    if not test_panel:
        flags.append({
            "field": "test_panel",
            "level": "AMBER",
            "code": "MISSING_TEST_PANEL",
            "message": "Clinical test panel could not be recognized. Please select CBC, HbA1c, Lipid Profile, Thyroid, LFT, KFT, Fasting Sugar, or Urine Routine."
        })

    # 6. Tube & Panel Compatibility Check
    if test_panel and tube_type and not tube_inferred:
        valid_tubes = RECOMMENDED_TUBES.get(test_panel, [])
        if valid_tubes and tube_type not in valid_tubes:
            flags.append({
                "field": "tube_type",
                "level": "AMBER",
                "code": "SPECIMEN_MISMATCH",
                "message": f"Clinical notice: Test '{test_panel}' typically requires {', '.join(valid_tubes)} tube, but '{tube_type}' was logged."
            })

    # 7. Low Audio Confidence Rule
    if confidence < CONFIDENCE_THRESHOLD:
        flags.append({
            "field": "confidence",
            "level": "AMBER",
            "code": "LOW_AUDIO_CONFIDENCE",
            "message": f"Acoustic confidence score is {int(confidence * 100)}% (below {int(CONFIDENCE_THRESHOLD * 100)}%). Please review all fields carefully before confirming."
        })

    return flags
