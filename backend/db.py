"""
LabPulse Voice - SQLite Database & Append-Only Clinical Audit Log
Zero hardcoded fake entries. Initial database starts with exactly 0 rows.
"""

import sqlite3
import json
import os
from datetime import datetime
from contextlib import contextmanager
from typing import Dict, Any, List, Optional, Generator

DEFAULT_DB_PATH = "/tmp/labpulse.db" if os.getenv("VERCEL") else os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "labpulse.db")


@contextmanager
def get_db_connection(db_path: str = DEFAULT_DB_PATH) -> Generator[sqlite3.Connection, None, None]:
    """Yields an open SQLite connection and guarantees closure on exit."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    """Initializes tables with 0 rows (zero seeded records)."""
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sample_id TEXT UNIQUE NOT NULL,
                patient_name TEXT,
                patient_phone TEXT,
                test_panel TEXT NOT NULL,
                tube_type TEXT NOT NULL,
                tube_inferred INTEGER DEFAULT 0,
                status TEXT NOT NULL,
                rejection_reason TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sample_id TEXT NOT NULL,
                raw_transcript TEXT NOT NULL,
                parsed_payload TEXT NOT NULL,
                confirmed_payload TEXT NOT NULL,
                edits_made TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()


def clear_all_data(db_path: str = DEFAULT_DB_PATH) -> None:
    """Clears all records for clean testing without file locks."""
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM samples")
        cursor.execute("DELETE FROM audit_logs")
        conn.commit()


def get_sample_by_id(sample_id: str, db_path: str = DEFAULT_DB_PATH) -> Optional[Dict[str, Any]]:
    """Fetch sample by sample_id."""
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM samples WHERE sample_id = ?", (sample_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def list_samples(status_filter: Optional[str] = None, db_path: str = DEFAULT_DB_PATH) -> List[Dict[str, Any]]:
    """List all samples, optionally filtered by status."""
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        if status_filter and status_filter.lower() != "all":
            cursor.execute("SELECT * FROM samples WHERE status = ? ORDER BY id DESC", (status_filter,))
        else:
            cursor.execute("SELECT * FROM samples ORDER BY id DESC")
        rows = cursor.fetchall()
        return [dict(r) for r in rows]


def get_ledger_metrics(db_path: str = DEFAULT_DB_PATH) -> Dict[str, int]:
    """Return counts for Total, Collected, Rejected, and Dispatched samples."""
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT count(*) as total FROM samples")
        total = cursor.fetchone()["total"]
        cursor.execute("SELECT count(*) as count FROM samples WHERE status = 'Collected'")
        collected = cursor.fetchone()["count"]
        cursor.execute("SELECT count(*) as count FROM samples WHERE status = 'Rejected'")
        rejected = cursor.fetchone()["count"]
        cursor.execute("SELECT count(*) as count FROM samples WHERE status = 'Dispatched'")
        dispatched = cursor.fetchone()["count"]
        return {
            "total": total,
            "collected": collected,
            "rejected": rejected,
            "dispatched": dispatched
        }


def save_or_update_sample(sample_data: Dict[str, Any], db_path: str = DEFAULT_DB_PATH) -> Dict[str, Any]:
    """Insert or update sample record in SQLite."""
    now = datetime.now().isoformat()
    sample_id = sample_data["sample_id"]

    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM samples WHERE sample_id = ?", (sample_id,))
        existing = cursor.fetchone()

        if existing:
            cursor.execute("""
                UPDATE samples SET
                    patient_name = ?,
                    patient_phone = ?,
                    test_panel = ?,
                    tube_type = ?,
                    tube_inferred = ?,
                    status = ?,
                    rejection_reason = ?,
                    notes = ?,
                    updated_at = ?
                WHERE sample_id = ?
            """, (
                sample_data.get("patient_name") or existing["patient_name"],
                sample_data.get("patient_phone") or existing["patient_phone"],
                sample_data.get("test_panel", existing["test_panel"]),
                sample_data.get("tube_type", existing["tube_type"]),
                1 if sample_data.get("tube_inferred") else 0,
                sample_data.get("status", existing["status"]),
                sample_data.get("rejection_reason"),
                sample_data.get("notes", ""),
                now,
                sample_id
            ))
        else:
            cursor.execute("""
                INSERT INTO samples (
                    sample_id, patient_name, patient_phone, test_panel,
                    tube_type, tube_inferred, status, rejection_reason,
                    notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                sample_id,
                sample_data.get("patient_name"),
                sample_data.get("patient_phone"),
                sample_data.get("test_panel", "CBC"),
                sample_data.get("tube_type", "EDTA"),
                1 if sample_data.get("tube_inferred") else 0,
                sample_data.get("status", "Collected"),
                sample_data.get("rejection_reason"),
                sample_data.get("notes", ""),
                now,
                now
            ))
        conn.commit()

        cursor.execute("SELECT * FROM samples WHERE sample_id = ?", (sample_id,))
        return dict(cursor.fetchone())


def record_audit_log(
    sample_id: str,
    raw_transcript: str,
    parsed_payload: Dict[str, Any],
    confirmed_payload: Dict[str, Any],
    edits_made: List[Dict[str, Any]],
    db_path: str = DEFAULT_DB_PATH
) -> Dict[str, Any]:
    """Append-only audit log recording every transcript, parsed entity, confirmed payload, and edits."""
    now = datetime.now().isoformat()
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO audit_logs (
                sample_id, raw_transcript, parsed_payload, confirmed_payload, edits_made, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (
            sample_id,
            raw_transcript,
            json.dumps(parsed_payload),
            json.dumps(confirmed_payload),
            json.dumps(edits_made),
            now
        ))
        conn.commit()
        log_id = cursor.lastrowid
        cursor.execute("SELECT * FROM audit_logs WHERE id = ?", (log_id,))
        return dict(cursor.fetchone())


def list_audit_logs(sample_id: Optional[str] = None, limit: int = 50, db_path: str = DEFAULT_DB_PATH) -> List[Dict[str, Any]]:
    """Retrieve audit trail entries."""
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        if sample_id:
            cursor.execute("SELECT * FROM audit_logs WHERE sample_id = ? ORDER BY id DESC LIMIT ?", (sample_id, limit))
        else:
            cursor.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["parsed_payload"] = json.loads(d["parsed_payload"])
            except Exception:
                pass
            try:
                d["confirmed_payload"] = json.loads(d["confirmed_payload"])
            except Exception:
                pass
            try:
                d["edits_made"] = json.loads(d["edits_made"])
            except Exception:
                pass
            result.append(d)
        return result


def get_recollection_queue(db_path: str = DEFAULT_DB_PATH) -> List[Dict[str, Any]]:
    """
    Returns all rejected samples needing recollection follow-up,
    including a tailored 1-click WhatsApp copyable message.
    """
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM samples WHERE status = 'Rejected' ORDER BY id DESC")
        rows = cursor.fetchall()
        recollection_items = []
        for r in rows:
            item = dict(r)
            item["whatsapp_message"] = generate_whatsapp_recall_message(item)
            recollection_items.append(item)
        return recollection_items


def generate_whatsapp_recall_message(sample: Dict[str, Any]) -> str:
    """Generate professional, personalized Hindi-English clinical recollection message for patient."""
    patient = sample.get("patient_name") or "Patient"
    sample_id = sample.get("sample_id", "N/A")
    test_panel = sample.get("test_panel", "Clinical Test")
    reason = sample.get("rejection_reason") or "Quality verification required"

    explanations = {
        "Hemolysis": "sample cellular breakdown (hemolysis)",
        "Clotted": "micro-clotting in the specimen vial",
        "Short Draw": "insufficient sample volume for complete diagnostic testing",
        "Lipemic": "elevated dietary lipids interfering with photometric reading",
        "Fasting Missing": "overnight 10-12 hour fasting requirement for accurate glucose/lipid evaluation",
        "Unlabeled": "barcode reconciliation and safety verification protocol"
    }
    clarified_reason = explanations.get(reason, reason)

    return (
        f"Namaste {patient},\n\n"
        f"This is an urgent quality update from your diagnostic care team at LabPulse.\n\n"
        f"Regarding your booking for *{test_panel}* (Sample ID: *{sample_id}*):\n"
        f"To ensure 100% diagnostic precision, a complimentary repeat sample recollection is required due to *{clarified_reason}*.\n\n"
        f"Priority Action:\n"
        f"1. You may walk in directly to our neighborhood collection bench.\n"
        f"2. Or reply to this message with your convenient time for a complimentary priority home re-draw.\n\n"
        f"Our team is committed to your health accuracy. Thank you for your cooperation.\n"
        f"— LabPulse Clinical Care Bench"
    )
