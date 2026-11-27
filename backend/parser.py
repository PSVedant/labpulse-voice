"""
LabPulse Voice - Deterministic Clinical Parser & Number Normalizer
Extracts clinical entities and standardizes spoken English / Hinglish clinical utterances.
"""

import re
from typing import Dict, Any, Optional, Tuple, List

# Spoken English and Hinglish number mappings
NUM_WORDS = {
    # English digits and numbers
    "zero": 0, "o": 0, "oh": 0, "nil": 0,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
    "hundred": 100, "thousand": 1000,
    
    # Hindi / Hinglish digits and numbers
    "shunya": 0, "sunya": 0,
    "ek": 1, "aik": 1,
    "do": 2, "doh": 2,
    "teen": 3, "tin": 3,
    "char": 4, "chaar": 4,
    "paanch": 5, "panch": 5,
    "chhe": 6, "che": 6, "chheh": 6,
    "saat": 7, "sat": 7,
    "aath": 8, "ath": 8,
    "nau": 9, "no": 9,
    "dus": 10, "das": 10,
    "gyarah": 11, "gyara": 11,
    "barah": 12, "bara": 12,
    "terah": 13, "tera": 13,
    "chaudah": 14, "chouda": 14,
    "pandrah": 15, "pandra": 15,
    "solah": 16, "sola": 16,
    "satrah": 17, "satra": 17,
    "atharah": 18, "athara": 18,
    "unnis": 19, "unnees": 19,
    "bees": 20, "bis": 20,
    "tees": 30, "tis": 30,
    "chalis": 40, "chaalees": 40,
    "pachaas": 50, "pachas": 50,
    "saath": 60, "sath": 60,
    "sattar": 70,
    "assi": 80, "assee": 80,
    "nabbe": 90, "nabbey": 90,
    "sau": 100, "so": 100,
    "hazar": 1000, "hazaar": 1000
}

# Multiplier modifiers like 'double four' -> '44', 'triple two' -> '222'
MULTIPLIERS = {
    "double": 2,
    "triple": 3,
}

# Test panel definitions with aliases and regex patterns
TEST_PANELS = {
    "CBC": [
        r"\bcbc\b", r"\bcomplete blood count\b", r"\bhemogram\b", r"\bfull blood count\b",
        r"\bc\s*b\s*c\b"
    ],
    "HbA1c": [
        r"\bhba1c\b", r"\bhb\s*a\s*1\s*c\b", r"\bglycated hemog\w*\b", r"\ba1c\b",
        r"\bhb\s*one\s*c\b", r"\bhba\s*one\s*c\b"
    ],
    "Lipid Profile": [
        r"\blipid profile\b", r"\blipid panel\b", r"\blipids\b", r"\bcholesterol profile\b",
        r"\bcholesterol panel\b"
    ],
    "Thyroid Panel": [
        r"\bthyroid panel\b", r"\bthyroid profile\b", r"\bthyroid\b", r"\btsh\b",
        r"\bt3\s*t4\b", r"\btft\b"
    ],
    "LFT": [
        r"\blft\b", r"\bl\s*f\s*t\b", r"\bliver function test\b", r"\bliver panel\b",
        r"\bliver profile\b"
    ],
    "KFT": [
        r"\bkft\b", r"\bk\s*f\s*t\b", r"\bkidney function test\b", r"\brenal function test\b",
        r"\brft\b", r"\brenal panel\b"
    ],
    "Fasting Blood Sugar": [
        r"\bfasting blood sugar\b", r"\bfbs\b", r"\bf\s*b\s*s\b", r"\bfasting sugar\b",
        r"\bfasting glucose\b", r"\bfasting blood glucose\b"
    ],
    "Urine Routine": [
        r"\burine routine\b", r"\burine analysis\b", r"\burine\s*r\s*[\/\s]?\s*m\b",
        r"\burine examination\b", r"\burine test\b", r"\burine r\s*m\b"
    ]
}

# Tube / specimen type mapping
TUBE_TYPES = {
    "EDTA": [
        r"\bedta\b", r"\be\s*d\s*t\s*a\b", r"\blavender\b", r"\bpurple top\b",
        r"\bpurple tube\b", r"\bwhole blood\b"
    ],
    "Fluoride": [
        r"\bfluoride\b", r"\bgrey top\b", r"\bgray top\b", r"\bsodium fluoride\b",
        r"\bgrey tube\b", r"\bgray tube\b"
    ],
    "Serum": [
        r"\bserum\b", r"\bred top\b", r"\bgold top\b", r"\bsst\b",
        r"\bplain tube\b", r"\bclot activator\b", r"\byellow top\b"
    ],
    "Citrate": [
        r"\bcitrate\b", r"\bsodium citrate\b", r"\bblue top\b", r"\blight blue\b",
        r"\bcoagulation tube\b"
    ],
    "Urine Cup": [
        r"\burine cup\b", r"\burine container\b", r"\bsterile cup\b",
        r"\burine bottle\b", r"\bcup\b"
    ]
}

# Auto-inference mapping: If test panel is identified but tube is not spoken
PANEL_TO_TUBE_DEFAULT = {
    "CBC": "EDTA",
    "HbA1c": "EDTA",
    "Fasting Blood Sugar": "Fluoride",
    "Lipid Profile": "Serum",
    "Thyroid Panel": "Serum",
    "LFT": "Serum",
    "KFT": "Serum",
    "Urine Routine": "Urine Cup"
}

# Status mapping
STATUS_MAPPING = {
    "Rejected": [
        r"\brejected\b", r"\breject\b", r"\bcancelled\b", r"\bcanceled\b",
        r"\bdiscarded\b", r"\binvalid\b", r"\bunusable\b", r"\brecall\b",
        r"\brecollection\b", r"\bre-collection\b", r"\breject vial\b"
    ],
    "Dispatched": [
        r"\bdispatched\b", r"\bdispatch\b", r"\bsent out\b", r"\bsent to ref\w*\b",
        r"\bin transit\b", r"\boutsourced\b", r"\bcourier\b"
    ],
    "Collected": [
        r"\bcollected\b", r"\breceived\b", r"\bdrawn\b", r"\bvalid\b",
        r"\baccepted\b", r"\bprocessed\b", r"\blogged\b", r"\bok\b"
    ]
}

# Rejection reasons
REJECTION_REASONS = {
    "Hemolysis": [
        r"\bhemolysis\b", r"\bhemolyzed\b", r"\bhemolysed\b", r"\blysed\b",
        r"\bbroken rbc\b", r"\bhemolytic\b", r"\bred serum\b"
    ],
    "Clotted": [
        r"\bclotted\b", r"\bclot\b", r"\bmicroclots\b", r"\bclot formed\b",
        r"\bfibrin clot\b"
    ],
    "Short Draw": [
        r"\bshort draw\b", r"\binsufficient volume\b", r"\binsufficient quantity\b",
        r"\blow volume\b", r"\blow quantity\b", r"\bless volume\b",
        r"\binadequate volume\b", r"\binadequate sample\b", r"\bunderfilled\b"
    ],
    "Lipemic": [
        r"\blipemic\b", r"\blipaemic\b", r"\bcloudy serum\b", r"\bmilky serum\b",
        r"\blipid turbidity\b", r"\bturbid\b"
    ],
    "Fasting Missing": [
        r"\bfasting missing\b", r"\bnon[- ]?fasting\b", r"\bpatient ate\b",
        r"\bpatient had food\b", r"\bnot fasting\b", r"\bwithout fasting\b",
        r"\bno fasting\b"
    ],
    "Unlabeled": [
        r"\bunlabeled\b", r"\bunlabelled\b", r"\bno label\b", r"\bmissing label\b",
        r"\bbarcode missing\b", r"\bmismatched label\b", r"\bno name on vial\b"
    ]
}


def normalize_spoken_numbers_in_text(text: str) -> str:
    """
    Transforms spoken number sequences (English and Hinglish) into digits.
    Example: 'sample two zero four' -> 'sample 204'
             'vial char sau do' -> 'vial 402'
             'sample double four five' -> 'sample 445'
    """
    words = re.findall(r"[\w'-]+|[^\w\s]", text.lower())
    result_words: List[str] = []
    i = 0
    n = len(words)

    while i < n:
        w = words[i]

        # Check if starting a number sequence or multiplier
        if (
            w in NUM_WORDS or
            w.isdigit() or
            (w in MULTIPLIERS and i + 1 < n and (words[i + 1] in NUM_WORDS or words[i + 1].isdigit()))
        ):
            num_tokens = []
            while i < n:
                curr = words[i]
                if curr in MULTIPLIERS and i + 1 < n:
                    mult = MULTIPLIERS[curr]
                    nxt = words[i + 1]
                    if nxt in NUM_WORDS and NUM_WORDS[nxt] < 10:
                        num_tokens.append(str(NUM_WORDS[nxt]) * mult)
                        i += 2
                        continue
                    elif nxt.isdigit() and len(nxt) == 1:
                        num_tokens.append(nxt * mult)
                        i += 2
                        continue
                if curr in NUM_WORDS or curr.isdigit():
                    num_tokens.append(curr)
                    i += 1
                else:
                    break
            
            converted = convert_num_sequence(num_tokens)
            result_words.append(converted)
            continue

        result_words.append(words[i])
        i += 1

    # Join words while keeping punctuation sensible
    res = " ".join(result_words)
    res = re.sub(r"\s+([,\.:\?])", r"\1", res)
    return res


def convert_num_sequence(tokens: List[str]) -> str:
    """
    Convert a list of consecutive number tokens into a standardized digit string.
    Supports single digits ('two', 'zero', 'four' -> '204')
    and composite Hindi/English hundreds ('four hundred two' / 'char sau do' -> '402').
    """
    contains_scale = any(t in ("hundred", "sau", "so", "thousand", "hazar", "hazaar") for t in tokens)
    
    if not contains_scale:
        digits = []
        for t in tokens:
            if t.isdigit():
                digits.append(t)
            elif t in NUM_WORDS:
                val = NUM_WORDS[t]
                digits.append(str(val))
        return "".join(digits)

    # Composite number evaluator
    total = 0
    current = 0
    for t in tokens:
        val = int(t) if t.isdigit() else NUM_WORDS.get(t, 0)
        if t in ("thousand", "hazar", "hazaar"):
            current = current if current != 0 else 1
            total += current * 1000
            current = 0
        elif t in ("hundred", "sau", "so"):
            current = current if current != 0 else 1
            current *= 100
        else:
            current += val
    total += current
    return str(total)


def extract_sample_id(text: str) -> Optional[str]:
    """
    Extracts and standardizes the Sample ID from normalized or raw text.
    Looks for patterns like 'sample 204', 'vial 105', 'smp 402', 'SMP-204', 'id 512'.
    """
    norm_text = normalize_spoken_numbers_in_text(text)
    
    # 1. Look for explicit keyword followed by digits or alphanumeric code
    match = re.search(r"\b(sample|smp|vial|lab|barcode)\b\s*[-_#:]*\s*([a-z0-9]+)\b", norm_text, re.IGNORECASE)
    if match:
        raw_val = match.group(2).upper()
        if raw_val.lower() == "id":
            sub_match = re.search(r"\b(?:sample|smp|vial|lab)\s+id\s*[-_#:]*\s*([a-z0-9]+)\b", norm_text, re.IGNORECASE)
            if sub_match:
                raw_val = sub_match.group(1).upper()
            else:
                raw_val = None
        
        if raw_val and raw_val.lower() not in {"collected", "rejected", "dispatched", "tube", "edta", "cbc"}:
            if raw_val.isdigit():
                return f"SMP-{raw_val}"
            elif "-" in raw_val:
                return raw_val
            else:
                return f"SMP-{raw_val}"

    # 2. Look for 'sample id <digits>' or 'id <digits>'
    match_id = re.search(r"\b(?:sample\s+id|vial\s+id|id|barcode|number|no)\s*[:#\s-]*([0-9]{2,8})\b", norm_text, re.IGNORECASE)
    if match_id:
        return f"SMP-{match_id.group(1)}"

    # 3. Look for any standalone 'SMP-xxx' format
    match_code = re.search(r"\b([A-Z]{2,4}-[0-9]{2,8})\b", text, re.IGNORECASE)
    if match_code:
        return match_code.group(1).upper()

    # 4. Fallback: isolated 3 to 6 digits preceded by test or vial
    match_digits = re.search(r"\b(?:vial|tube|barcode|patient)?\s*([0-9]{3,6})\b", norm_text, re.IGNORECASE)
    if match_digits:
        return f"SMP-{match_digits.group(1)}"

    return None


def extract_test_panel(text: str) -> Optional[str]:
    """Extract clinical test panel from text."""
    lower = text.lower()
    for panel, patterns in TEST_PANELS.items():
        for pat in patterns:
            if re.search(pat, lower, re.IGNORECASE):
                return panel
    return None


def extract_tube_type(text: str, test_panel: Optional[str] = None) -> Tuple[Optional[str], bool]:
    """
    Extract tube type. Returns (tube_type, was_inferred).
    If not explicitly spoken, infers based on test_panel and marks inferred=True.
    """
    lower = text.lower()
    for tube, patterns in TUBE_TYPES.items():
        for pat in patterns:
            if re.search(pat, lower, re.IGNORECASE):
                return tube, False

    # Inference fallback
    if test_panel and test_panel in PANEL_TO_TUBE_DEFAULT:
        return PANEL_TO_TUBE_DEFAULT[test_panel], True

    return None, False


def extract_status(text: str) -> str:
    """Extract workflow status. Defaults to 'Collected' if test was mentioned and not rejected."""
    lower = text.lower()
    for status, patterns in STATUS_MAPPING.items():
        for pat in patterns:
            if re.search(pat, lower, re.IGNORECASE):
                return status
    return "Collected"


def extract_rejection_reason(text: str, status: str) -> Optional[str]:
    """Extract rejection reason if present."""
    lower = text.lower()
    for reason, patterns in REJECTION_REASONS.items():
        for pat in patterns:
            if re.search(pat, lower, re.IGNORECASE):
                return reason
    return None


def extract_patient_info(text: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Optional extractor for spoken patient name and 10-digit phone number.
    e.g., 'patient rahul sharma', 'collected Priya Sharma phone 9876543210'
    """
    norm_text = normalize_spoken_numbers_in_text(text)
    
    # Phone number extraction
    phone = None
    phone_match = re.search(r"\b(?:phone|mobile|contact|number)?\s*([6-9]\d{9})\b", norm_text)
    if phone_match:
        phone = phone_match.group(1)

    # Patient name extraction
    name = None
    # Pattern 1: Explicit prefix 'patient', 'mr', 'mrs', 'ms', 'for'
    name_match = re.search(r"\b(?:patient|patient\s+name|mr|mrs|ms|for)\s+([a-zA-Z]{2,15}(?:\s+[a-zA-Z]{2,15})?)\b", text, re.IGNORECASE)
    if name_match:
        extracted = name_match.group(1).strip()
        stop_words = {"cbc", "lft", "kft", "sample", "vial", "edta", "serum", "rejected", "collected"}
        if extracted.lower() not in stop_words:
            name = extracted.title()

    # Pattern 2: Name followed by phone/mobile keyword (e.g. 'Priya Sharma phone 9876543210')
    if not name:
        name_phone_match = re.search(r"\b([a-zA-Z]{2,15}(?:\s+[a-zA-Z]{2,15})?)\s+(?:phone|mobile|contact)\b", text, re.IGNORECASE)
        if name_phone_match:
            extracted = name_phone_match.group(1).strip()
            stop_words = {"cbc", "lft", "kft", "sample", "vial", "edta", "serum", "rejected", "collected", "tube"}
            if extracted.lower() not in stop_words:
                name = extracted.title()

    return name, phone


def parse_clinical_utterance(transcript: str, confidence: float = 1.0) -> Dict[str, Any]:
    """
    Master parser for spoken bench transcript.
    Returns structured entity dictionary.
    """
    norm_text = normalize_spoken_numbers_in_text(transcript)
    sample_id = extract_sample_id(transcript)
    test_panel = extract_test_panel(transcript)
    tube_type, tube_inferred = extract_tube_type(transcript, test_panel)
    status = extract_status(transcript)
    rejection_reason = extract_rejection_reason(transcript, status)
    patient_name, patient_phone = extract_patient_info(transcript)

    return {
        "raw_transcript": transcript,
        "normalized_transcript": norm_text,
        "sample_id": sample_id,
        "test_panel": test_panel,
        "tube_type": tube_type,
        "tube_inferred": tube_inferred,
        "status": status,
        "rejection_reason": rejection_reason,
        "patient_name": patient_name,
        "patient_phone": patient_phone,
        "confidence": round(confidence, 3),
        "notes": ""
    }
