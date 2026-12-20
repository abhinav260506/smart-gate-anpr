import re
from typing import Tuple, Dict, Any, List

INDIAN_STATE_CODES = {
    "AN": "Andaman & Nicobar", "AP": "Andhra Pradesh", "AR": "Arunachal Pradesh",
    "AS": "Assam", "BR": "Bihar", "CG": "Chhattisgarh", "CH": "Chandigarh",
    "DD": "Daman & Diu", "DL": "Delhi", "DN": "Dadra & Nagar Haveli", "GA": "Goa",
    "GJ": "Gujarat", "HP": "Himachal Pradesh", "HR": "Haryana", "JH": "Jharkhand",
    "JK": "Jammu & Kashmir", "KA": "Karnataka", "KL": "Kerala", "LA": "Ladakh",
    "LD": "Lakshadweep", "MH": "Maharashtra", "ML": "Meghalaya", "MN": "Manipur",
    "MP": "Madhya Pradesh", "MZ": "Mizoram", "NL": "Nagaland", "OD": "Odisha",
    "PB": "Punjab", "PY": "Puducherry", "RJ": "Rajasthan", "SK": "Sikkim",
    "TN": "Tamil Nadu", "TR": "Tripura", "TS": "Telangana", "UK": "Uttarakhand",
    "UP": "Uttar Pradesh", "WB": "West Bengal"
}

# OCR character ambiguity mapping
CHAR_TO_DIGIT = {'O': '0', 'Q': '0', 'D': '0', 'I': '1', 'L': '1', 'Z': '2', 'S': '5', 'B': '8', 'G': '6'}
DIGIT_TO_CHAR = {'0': 'O', '1': 'I', '2': 'Z', '5': 'S', '8': 'B', '6': 'G', '4': 'A'}

# Regex patterns for Indian Vehicle Registrations
# 1. Standard: 2 letters (state) + 1-2 digits (district) + 0-3 letters (series) + 4 digits (unique)
PATTERN_STANDARD = re.compile(r"^([A-Z]{2})([0-9]{1,2})([A-Z]{0,3})([0-9]{4})$")
# 2. Bharat Series: 2 digits (year) + 'BH' + 4 digits + 1-2 letters
PATTERN_BHARAT = re.compile(r"^([0-9]{2})(BH)([0-9]{4})([A-Z]{1,2})$")

def clean_raw_plate(raw_text: str) -> str:
    """Strip whitespace, dashes, dots, and common ANPR noise prefixes like 'IND'."""
    if not raw_text:
        return ""
    # Uppercase and remove all non-alphanumeric chars
    cleaned = re.sub(r"[^A-Za-z0-9]", "", raw_text).upper()
    # Remove 'IND' prefix if accidentally captured from Indian HSRP plates
    # (OCR often merges the strip into the text, e.g. "INDDL01C4325" or "INTS07FA5566").
    if cleaned.startswith("IN") and len(cleaned) >= 8:
        for cut in (3, 2):
            rest = cleaned[cut:]
            if cleaned[:cut] in ("IND", "IN") and len(rest) >= 6 and (
                rest[:2] in INDIAN_STATE_CODES or rest[2:4] == "BH"
            ):
                cleaned = rest
                break
    return cleaned

def fix_positional_ambiguity(text: str) -> Tuple[str, List[str]]:
    """
    Applies contextual heuristics to resolve character ambiguity (O vs 0, I vs 1, Z vs 2, etc.)
    based on standard Indian plate format structure.
    Returns (corrected_text, list_of_corrections).
    """
    corrections = []
    if len(text) < 8 or len(text) > 12:
        return text, corrections

    # Strip leading noise character if 'BH' or state code is offset by 1 position
    if len(text) >= 10:
        if "BH" in text[2:5]:
            bh_pos = text.find("BH")
            if bh_pos > 2:
                corrections.append(f"Trimmed leading noise prefix: {text[:bh_pos-2]}")
                text = text[bh_pos - 2:]
        elif text[1:3] in INDIAN_STATE_CODES and text[:2] not in INDIAN_STATE_CODES:
            corrections.append(f"Trimmed leading noise char: {text[0]}")
            text = text[1:]

    chars = list(text)

    # Check for Bharat (BH) series: e.g., 22BH1234AA
    if len(chars) >= 9 and "".join(chars[2:4]) in ["BH", "8H", "88", "B8"]:
        # First 2 positions are year digits
        for i in (0, 1):
            if chars[i] in CHAR_TO_DIGIT:
                corrections.append(f"BH Year pos {i}: {chars[i]}->{CHAR_TO_DIGIT[chars[i]]}")
                chars[i] = CHAR_TO_DIGIT[chars[i]]
        # Positions 2-3 are BH
        if chars[2] != 'B':
            corrections.append(f"BH code pos 2: {chars[2]}->B")
            chars[2] = 'B'
        if chars[3] != 'H':
            corrections.append(f"BH code pos 3: {chars[3]}->H")
            chars[3] = 'H'
        # Next 4 are digits (positions 4 to 7)
        for i in range(4, min(8, len(chars))):
            if chars[i] in CHAR_TO_DIGIT:
                corrections.append(f"BH Number pos {i}: {chars[i]}->{CHAR_TO_DIGIT[chars[i]]}")
                chars[i] = CHAR_TO_DIGIT[chars[i]]
        # Remaining trailing positions (8 to end) are series letters
        for i in range(8, len(chars)):
            if chars[i] in DIGIT_TO_CHAR:
                corrections.append(f"BH Series pos {i}: {chars[i]}->{DIGIT_TO_CHAR[chars[i]]}")
                chars[i] = DIGIT_TO_CHAR[chars[i]]
        return "".join(chars), corrections

    # Standard format: State(2 chars) + District(2 digits) + Series(0-3 chars) + Number(4 digits)
    # Positions 0 and 1 MUST be letters (State code)
    if len(chars) >= 2:
        for i in (0, 1):
            if chars[i] in DIGIT_TO_CHAR:
                corrections.append(f"State code pos {i}: {chars[i]}->{DIGIT_TO_CHAR[chars[i]]}")
                chars[i] = DIGIT_TO_CHAR[chars[i]]

    # Positions 2 and 3 are district digits
    if len(chars) >= 4:
        for i in (2, 3):
            if chars[i] in CHAR_TO_DIGIT:
                corrections.append(f"District code pos {i}: {chars[i]}->{CHAR_TO_DIGIT[chars[i]]}")
                chars[i] = CHAR_TO_DIGIT[chars[i]]

    # Positions between district (pos 4) and last 4 chars are series letters (e.g. 'Z' in UP16Z9876)
    if len(chars) >= 9:
        num_start = len(chars) - 4
        for i in range(4, num_start):
            if chars[i] in DIGIT_TO_CHAR:
                corrections.append(f"Series letter pos {i}: {chars[i]}->{DIGIT_TO_CHAR[chars[i]]}")
                chars[i] = DIGIT_TO_CHAR[chars[i]]

    # Last 4 characters are registration digits
    if len(chars) >= 8:
        for i in range(len(chars) - 4, len(chars)):
            if chars[i] in CHAR_TO_DIGIT:
                corrections.append(f"Unique number pos {i}: {chars[i]}->{CHAR_TO_DIGIT[chars[i]]}")
                chars[i] = CHAR_TO_DIGIT[chars[i]]

    return "".join(chars), corrections

def validate_and_normalize_plate(raw_text: str) -> Dict[str, Any]:
    """
    Validates and normalizes an Indian license plate string.
    Strictly preserves raw input and returns parsed metadata and corrections applied.
    """
    raw_input = raw_text if raw_text is not None else ""
    cleaned = clean_raw_plate(raw_input)
    if not cleaned:
        return {
            "raw_input": raw_input,
            "is_valid": False,
            "normalized": "",
            "formatted": "",
            "state_code": None,
            "state_name": None,
            "series_type": "UNKNOWN",
            "corrections_applied": []
        }

    corrections_log = []

    # First attempt: check direct matches
    matched_standard = PATTERN_STANDARD.match(cleaned)
    matched_bh = PATTERN_BHARAT.match(cleaned)

    # If no direct match, apply positional disambiguation heuristic and test again
    if not matched_standard and not matched_bh:
        candidate, corr = fix_positional_ambiguity(cleaned)
        matched_standard = PATTERN_STANDARD.match(candidate)
        matched_bh = PATTERN_BHARAT.match(candidate)
        if matched_standard or matched_bh:
            cleaned = candidate
            corrections_log.extend(corr)

    if matched_standard:
        state, district, series, number = matched_standard.groups()
        # Disambiguation: If district has 1 digit and series has 2+ letters starting with digit-like char (e.g. MH 1 ZAB -> MH 12 AB)
        if len(district) == 1 and len(series) >= 2 and series[0] in CHAR_TO_DIGIT:
            rep_digit = CHAR_TO_DIGIT[series[0]]
            corrections_log.append(f"District pos 3 partition repair: {series[0]}->{rep_digit}")
            district = district + rep_digit
            series = series[1:]

        is_known_state = state in INDIAN_STATE_CODES
        formatted = f"{state} {district.zfill(2)} {series} {number}".strip() if series else f"{state} {district.zfill(2)} {number}"
        return {
            "raw_input": raw_input,
            "is_valid": is_known_state,
            "normalized": f"{state}{district}{series}{number}",
            "formatted": formatted,
            "state_code": state,
            "state_name": INDIAN_STATE_CODES.get(state, "Unknown State"),
            "district_code": district,
            "series": series,
            "unique_number": number,
            "series_type": "STANDARD",
            "corrections_applied": corrections_log
        }


    if matched_bh:
        year, bh, number, series = matched_bh.groups()
        return {
            "raw_input": raw_input,
            "is_valid": True,
            "normalized": f"{year}BH{number}{series}",
            "formatted": f"{year} BH {number} {series}",
            "state_code": "BH",
            "state_name": "Bharat Series (All-India)",
            "district_code": None,
            "series": series,
            "unique_number": number,
            "series_type": "BHARAT_SERIES",
            "corrections_applied": corrections_log
        }

    # Fallback for slightly non-standard or partial captures
    return {
        "raw_input": raw_input,
        "is_valid": False,
        "normalized": cleaned,
        "formatted": cleaned,
        "state_code": cleaned[:2] if len(cleaned) >= 2 and cleaned[:2] in INDIAN_STATE_CODES else None,
        "state_name": INDIAN_STATE_CODES.get(cleaned[:2], None) if len(cleaned) >= 2 else None,
        "series_type": "PARTIAL_OR_CUSTOM",
        "corrections_applied": corrections_log
    }

