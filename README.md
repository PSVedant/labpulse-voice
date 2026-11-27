# LabPulse Voice — Voice-First Clinical Bench & Recollection Prototype

> **Build for Bharat (Scaler x Wispr Flow) — Round 2 Hackathon Prototype**  
> **Theme:** Healthcare Access — Diagnostics & Phlebotomy Workflow Automation for Bharat  
> **Deployment Target:** CPU-Only Hardware (Laptop / Desktop), Zero GPU Required, Zero Secrets Required

---

## 1. Executive Summary & Clinical Context

In Tier-2 and Tier-3 Indian cities, standalone diagnostic clinics, franchise sample collection booths, and neighborhood pathology labs handle hundreds of blood vials daily under high stress. Phlebotomists and bench technicians face critical workflow bottlenecks:
- **Gloved Phlebotomy Constraint:** Technicians must repeatedly deglove, sanitize, and tap on tiny smartphone screens or physical logbooks, causing cross-contamination risks and logging fatigue.
- **Specimen Rejection Delays:** Vials rejected due to **Hemolysis**, **Micro-clots**, **Short Draw**, **Lipemic Serum**, or **Fasting Missing** often sit unnoticed for hours before the patient is informed, delaying critical treatment.
- **Accreditation & Audit Trails:** NABL and ISO 15189 quality guidelines require an immutable audit trail of who verified the specimen, what corrections were made, and when.

**LabPulse Voice** solves this by providing a hands-free, voice-first clinical bench registry. Technicians simply speak clinical observations (in English or Hinglish), and the system transcribes, normalizes, evaluates deterministic rules, triggers patient recollection follow-ups, and records an append-only audit log.

---

## 2. Core Architecture & Engineering Highlights

```
+-----------------------------------------------------------------------------------+
|                           LabPulse Voice Architecture                             |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  [ Voice Input ] ---> [ MediaRecorder / Web Speech ] ---> [ /api/transcribe ]    |
|                                                                    |              |
|                                           +------------------------+              |
|                                           v                                       |
|                  [ STT Engine: faster-whisper tiny INT8 (CPU) ]                   |
|                  * Zero API Keys Required * Fully Offline                         |
|                                           |                                       |
|                                           v                                       |
|              [ Deterministic Clinical Parser (parser.py) ]                        |
|              * English/Hinglish Number Normalizer ('char sau do' -> 402)          |
|              * Clinical Entity Extraction (Test, Tube, Status, Reason)            |
|              * Specimen Auto-Inference (CBC -> EDTA, Sugar -> Fluoride)           |
|                                           |                                       |
|                                           v                                       |
|              [ Deterministic Rule Engine (rules.py) ]                             |
|              * AMBER: Rejected without Rejection Reason                           |
|              * AMBER: Existing Sample ID Status Conflict                          |
|              * AMBER: Inferred Tube Type Verification Notice                      |
|              * AMBER: Low Speech Confidence Score Alert                           |
|                                           |                                       |
|                                           v                                       |
|    +-------------------------------------------------------------------------+    |
|    |           Confirmation Card & Spoken Readback (SpeechSynthesis)          |    |
|    +-------------------------------------------------------------------------+    |
|                                           |                                       |
|                                [ Confirm & Save ]                                 |
|                                           |                                       |
|                   +-----------------------+-----------------------+               |
|                   v                                               v               |
|         [ SQLite: samples table ]                      [ SQLite: audit_logs ]     |
|         * Zero seeded rows on boot                     * Raw speech transcript    |
|         * Live registry metrics                        * Parsed vs Confirmed diff |
|         * Recollection Queue (WhatsApp)                * ISO 15189 compliance     |
|                                                                                   |
+-----------------------------------------------------------------------------------+
```

### Key Engineering Features:
1. **Zero Keys & Pure CPU Execution:** Runs local `faster-whisper` (`tiny` model, `int8` quantization, multi-threaded CPU) out-of-the-box. Optional `GROQ_API_KEY` or `OPENAI_API_KEY` can be configured as cloud fallbacks, but are **100% optional**.
2. **Deterministic Clinical Parser (`backend/parser.py`):**
   - Normalizes spoken numbers in English and Hinglish (e.g., *"sample two zero four"* $\rightarrow$ `SMP-204`, *"vial char sau do"* $\rightarrow$ `SMP-402`, *"double four five"* $\rightarrow$ `SMP-445`).
   - Extracts Test Panels: `CBC`, `HbA1c`, `Lipid Profile`, `Thyroid Panel`, `LFT`, `KFT`, `Fasting Blood Sugar`, `Urine Routine`.
   - Extracts Specimen Tubes: `EDTA`, `Fluoride`, `Serum`, `Citrate`, `Urine Cup`.
   - Auto-infers standard tube types if omitted (e.g. `CBC` $\rightarrow$ `EDTA`, `Fasting Sugar` $\rightarrow$ `Fluoride`), flagging `tube_inferred=True`.
3. **Deterministic Rule Engine (`backend/rules.py`):**
   - Flags **AMBER** if `status == "Rejected"` and no rejection reason is detected.
   - Flags **AMBER** if Sample ID is missing or already exists in SQLite with a conflicting status.
   - Flags **AMBER** if tube type was auto-inferred or if acoustic confidence is below 65%.
4. **Patient Recollection Queue & 1-Click WhatsApp Dispatch:**
   - Automatically queues rejected vials.
   - Generates tailored bilingual patient communications explaining the clinical reason (Hemolysis, Clotted, Short Draw, Lipemic, Fasting Missing, Unlabeled) with a single-click copy button.
5. **Append-Only Clinical Audit Log:**
   - Table `audit_logs` records raw transcript, initial parsed payload, confirmed payload, and an exact diff of technician corrections.
6. **Zero Seed Policy:**
   - The database starts with exactly **0 rows**. Every entry comes from user speech or test interaction.

---

## 3. Strict Frontend Design System — "Ease Health" Botanical Greenhouse

The frontend adheres strictly to the **Ease Health** botanical design language:
- **Shadowless Surface Hierarchy:** `box-shadow: none !important;` across all elements. Depth is achieved strictly through tinted surface washes, hairline borders, and generous padding.
- **Color Palette:**
  - `Cream Paper` (`#fffefc`): Page canvas
  - `Keylime Wash` (`#e1f4df`): Primary tinted cards & panels
  - `Mint Veil` (`#cfe7d3`): Dividers, accents, active sliders
  - `Sage Mist` (`#b1dbb8`): Heavier feature panels
  - `Slate Hush` (`#b6ced5`): Cool showcase tags & specimen pill
  - `Forest Ink` (`#0f3e17`): Primary typography, icons, CTA buttons (hover `#0c2f10`)
  - `Charcoal` (`#222222`): Body text
  - `Border Mist` (`#efeeeb`): Hairline boundary dividers
- **Typography:**
  - Display Serifs: Google Fonts `'Cormorant Garamond'` (Weight `300`) with tight letter-spacing (`-0.01em` to `-0.03em`). Never bolded.
  - UI Sans: `'Inter'` (Weights `300`, `400`, `600`).
  - Eyebrows: `11px`, Weight `600`, Uppercase, `0.08em` tracking.
- **Radii & Layout:**
  - Cards & Buttons: `14px` border radius (`999px` pill tags).
  - Centered `1200px` max-width container with comfortable `28px–42px` padding.

---

## 4. Quick Start (Zero Keys Required)

### Option A: Run via Docker (Recommended)
Pre-caches the model during build so runtime requires zero internet:
```bash
# 1. Build and boot container on port 3000
docker compose up --build

# 2. Open in your browser:
# http://localhost:3000
```

### Option B: Run Directly on Python (Local CPU)
```bash
# 1. Clone/navigate to project directory
cd labpulse-voice

# 2. Install requirements
pip install -r requirements.txt

# 3. Start FastAPI server on port 3000
python backend/main.py

# 4. Open http://localhost:3000 in your browser
```

---

## 5. Verification & Test Suite

The project includes a comprehensive `pytest` test suite covering number normalization, clinical entity extraction, deterministic rules, SQLite persistence, and API endpoints.

To run tests:
```bash
python -m pytest tests -v
```

### Test Suite Summary:
```
tests/test_parser.py ......................... PASSED
tests/test_rules.py .......................... PASSED
tests/test_db_audit.py ....................... PASSED
tests/test_api.py ............................ PASSED

============================= 23 passed in 0.93s =============================
```

---

## 6. Directory Structure

```
labpulse-voice/
|-- backend/
|   |-- __init__.py
|   |-- main.py              # FastAPI server & endpoints (Port 3000)
|   |-- parser.py            # Number normalizer & clinical entity parser
|   |-- rules.py             # Deterministic clinical rule engine
|   |-- db.py                # SQLite schema, zero-seed ledger & audit logs
|   |-- transcribe.py        # faster-whisper INT8 CPU STT engine
|-- frontend/
|   |-- index.html           # Botanical Greenhouse clinical bench UI
|   |-- style.css            # Strict flat design system (Cream Paper)
|   |-- app.js               # Audio capture, readback & workspace controller
|-- tests/
|   |-- __init__.py
|   |-- test_parser.py       # Number normalization & clinical entity tests
|   |-- test_rules.py        # Deterministic rule flag tests
|   |-- test_db_audit.py     # SQLite persistence & audit log tests
|   |-- test_api.py          # FastAPI endpoint integration tests
|-- data/                    # SQLite database storage (labpulse.db)
|-- Dockerfile               # Pre-caches tiny INT8 model for offline CPU run
|-- docker-compose.yml       # Maps 3000:3000
|-- requirements.txt         # Clean, pinned dependencies
|-- .env.example             # Placeholder environment variables
|-- pytest.ini               # Test configuration
`-- README.md                # Project documentation
```
