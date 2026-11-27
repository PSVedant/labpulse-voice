"""
LabPulse Voice - FastAPI Backend Server
Build for Bharat (Scaler x Wispr Flow) Round 2 Hackathon Prototype.
Theme: Healthcare Access - Voice-First Clinical Bench & Sample Recollection Workflow.
Served on Port 3000.
"""

import os
import sys
from typing import Optional, Dict, Any, List
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Ensure backend modules can be imported
sys.path.insert(0, os.path.dirname(__file__))

from parser import parse_clinical_utterance, normalize_spoken_numbers_in_text
from rules import evaluate_rules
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
from transcribe import transcribe_audio_bytes, get_available_engines

# Initialize database on startup with 0 seeded rows
init_db()

app = FastAPI(
    title="LabPulse Voice API",
    description="Voice-First Clinical Bench & Sample Recollection Prototype for Neighborhood Labs",
    version="2.0.0"
)

# Enable CORS for local testing and multi-device phlebotomy tablets
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Pydantic Schemas
class ParseRequest(BaseModel):
    text: str = Field(..., description="Spoken transcript or typed clinical utterance")
    confidence: float = Field(default=1.0, description="Speech confidence score 0.0 - 1.0")


class ConfirmPayload(BaseModel):
    sample_id: str
    patient_name: Optional[str] = None
    patient_phone: Optional[str] = None
    test_panel: str
    tube_type: str
    tube_inferred: bool = False
    status: str
    rejection_reason: Optional[str] = None
    notes: Optional[str] = ""
    raw_transcript: str = ""
    parsed_payload: Dict[str, Any] = Field(default_factory=dict)


@app.get("/api/health")
def health_check():
    """Health status and configuration."""
    metrics = get_ledger_metrics()
    engines = get_available_engines()
    return {
        "status": "healthy",
        "service": "LabPulse Voice Clinical Bench",
        "port": 3000,
        "sample_count": metrics["total"],
        "metrics": metrics,
        "engines": engines,
        "zero_keys_mode": True
    }


@app.get("/api/engines")
def list_engines():
    """Returns available STT engines."""
    return get_available_engines()


@app.post("/api/transcribe")
async def transcribe_audio_endpoint(
    audio: UploadFile = File(...),
    engine: str = Form("local"),
    language: Optional[str] = Form("en"),
    client_transcript: Optional[str] = Form(None)
):
    """
    Transcribes audio file using faster-whisper INT8 CPU (or optional cloud API),
    parses clinical entities, checks database for conflicts, and computes deterministic rules.
    Fuses browser Web Speech API live preview if provided.
    """
    contents = await audio.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Empty audio file provided.")

    filename = audio.filename or "audio.webm"
    ext = filename.split(".")[-1] if "." in filename else "webm"

    # Transcribe audio via local CPU faster-whisper or configured engine
    stt_result = transcribe_audio_bytes(
        audio_data=contents,
        file_extension=ext,
        engine=engine,
        language=language
    )

    whisper_transcript = stt_result["transcript"].strip()
    confidence = stt_result["confidence"]

    # Acoustic fusion: If browser Web Speech API captured more words on Indian accent, use the richer text
    final_transcript = whisper_transcript
    if client_transcript and client_transcript.strip():
        ct = client_transcript.strip()
        if not whisper_transcript:
            final_transcript = ct
            confidence = max(confidence, 0.95)
        else:
            parsed_w = parse_clinical_utterance(whisper_transcript)
            parsed_c = parse_clinical_utterance(ct)
            # If Web Speech API got sample_id or test_panel that whisper missed
            if (not parsed_w["sample_id"] and parsed_c["sample_id"]) or (len(ct.split()) > len(whisper_transcript.split()) + 2):
                final_transcript = ct
                confidence = max(confidence, 0.92)

    stt_result["transcript"] = final_transcript
    stt_result["confidence"] = confidence

    # Parse clinical entities
    parsed = parse_clinical_utterance(final_transcript, confidence=confidence)

    # Check for existing sample in database to evaluate conflicting status
    existing = None
    if parsed["sample_id"]:
        existing = get_sample_by_id(parsed["sample_id"])

    # Evaluate deterministic clinical and operational rules
    rules = evaluate_rules(parsed, existing_sample=existing)

    return {
        "transcription": stt_result,
        "parsed": parsed,
        "existing_sample": existing,
        "rules": rules
    }


@app.post("/api/parse")
def parse_text_endpoint(req: ParseRequest):
    """
    Deterministic clinical entity extraction for typed or Web Speech API live preview.
    """
    parsed = parse_clinical_utterance(req.text, confidence=req.confidence)
    existing = None
    if parsed["sample_id"]:
        existing = get_sample_by_id(parsed["sample_id"])

    rules = evaluate_rules(parsed, existing_sample=existing)

    return {
        "parsed": parsed,
        "existing_sample": existing,
        "rules": rules
    }


@app.get("/api/samples")
def get_samples(status: Optional[str] = Query(None, description="Filter: all, Collected, Rejected, Dispatched")):
    """List recorded samples and summary metrics."""
    samples = list_samples(status_filter=status)
    metrics = get_ledger_metrics()
    return {
        "samples": samples,
        "metrics": metrics
    }


@app.post("/api/confirm")
def confirm_entry(payload: ConfirmPayload):
    """
    Confirms and saves the clinical bench entry into SQLite and writes to append-only audit log.
    Computes diff between initial parsed payload and final confirmed entry.
    """
    if not payload.sample_id:
        raise HTTPException(status_code=400, detail="Sample ID is required to confirm entry.")

    sample_dict = {
        "sample_id": payload.sample_id,
        "patient_name": payload.patient_name,
        "patient_phone": payload.patient_phone,
        "test_panel": payload.test_panel,
        "tube_type": payload.tube_type,
        "tube_inferred": payload.tube_inferred,
        "status": payload.status,
        "rejection_reason": payload.rejection_reason if payload.status == "Rejected" else None,
        "notes": payload.notes or ""
    }

    # Save to SQLite
    saved_sample = save_or_update_sample(sample_dict)

    # Compute edits made between initial parsed payload and confirmed payload
    edits_made: List[Dict[str, Any]] = []
    initial = payload.parsed_payload or {}

    keys_to_compare = ["sample_id", "patient_name", "patient_phone", "test_panel", "tube_type", "status", "rejection_reason"]
    for k in keys_to_compare:
        val_initial = initial.get(k)
        val_final = sample_dict.get(k)
        if val_initial != val_final:
            edits_made.append({
                "field": k,
                "parsed_value": val_initial,
                "confirmed_value": val_final
            })

    # Record append-only audit trail
    audit_entry = record_audit_log(
        sample_id=payload.sample_id,
        raw_transcript=payload.raw_transcript,
        parsed_payload=initial,
        confirmed_payload=sample_dict,
        edits_made=edits_made
    )

    metrics = get_ledger_metrics()

    return {
        "success": True,
        "sample": saved_sample,
        "audit_entry": audit_entry,
        "edits_count": len(edits_made),
        "metrics": metrics
    }


@app.get("/api/recollection-queue")
def get_recollection_queue_endpoint():
    """Returns patient recollection queue for rejected vials with copyable WhatsApp message."""
    queue = get_recollection_queue()
    return {
        "queue": queue,
        "count": len(queue)
    }


@app.get("/api/audit-logs")
def get_audit_trail(sample_id: Optional[str] = None, limit: int = 50):
    """Returns append-only audit trail."""
    logs = list_audit_logs(sample_id=sample_id, limit=limit)
    return {
        "logs": logs,
        "total": len(logs)
    }


# Serve static frontend files from ../frontend
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
if os.path.exists(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    # Clean run on port 3000
    uvicorn.run("main:app", host="0.0.0.0", port=3000, reload=False)
