"""
GS1-128 / Pharmacy Barcode Parser Utility.
Parses standard GS1 Application Identifiers:
- (01) 14-digit GTIN / Product Code
- (10) Batch / Lot Number (variable length up to GS separator \x1d or next known AI)
- (17) Expiry Date in YYMMDD format -> ISO YYYY-MM-DD (handles day '00' as end-of-month)
- (21) Serial Number
Also supports plain EAN-13 / SKU / medicine_code / batch_number lookups.
"""
import calendar
import re
from datetime import date
from typing import Any, Dict, Optional


def _parse_gs1_yymmdd(raw: str) -> Optional[str]:
    if not raw or len(raw) != 6 or not raw.isdigit():
        return None
    yy = int(raw[:2])
    mm = int(raw[2:4])
    dd = int(raw[4:6])
    year = 2000 + yy if yy <= 79 else 1900 + yy
    if not (1 <= mm <= 12):
        return None
    last_day = calendar.monthrange(year, mm)[1]
    day = last_day if dd == 0 else min(max(dd, 1), last_day)
    try:
        return date(year, mm, day).isoformat()
    except ValueError:
        return None


def parse_gs1_barcode(raw_barcode: str) -> Dict[str, Any]:
    raw = (raw_barcode or "").strip()
    if not raw:
        raise ValueError("Barcode string cannot be empty.")

    result: Dict[str, Any] = {
        "raw": raw,
        "format": "PLAIN",
        "gtin": None,
        "batch_number": None,
        "expiry_date": None,
        "serial_number": None,
        "lookup_code": raw,
    }

    # Format A: Parenthesized human-readable GS1 e.g. "(01)08901234567890(17)271231(10)BATCH42"
    if "(" in raw and ")" in raw:
        tokens = re.findall(r"\((\d{2,4})\)([^(]+)", raw)
        if tokens:
            result["format"] = "GS1"
            for ai, val in tokens:
                val = val.replace("\x1d", "").strip()
                if ai == "01":
                    result["gtin"] = val
                elif ai == "10":
                    result["batch_number"] = val.upper()
                elif ai == "17":
                    result["expiry_date"] = _parse_gs1_yymmdd(val[:6])
                elif ai == "21":
                    result["serial_number"] = val
            result["lookup_code"] = result["gtin"] or result["batch_number"] or raw
            return result

    # Format B: Raw GS1 string starting with '01' + 14 digits followed by AIs 17 / 10 / 21
    clean = raw.lstrip("]C1d2Q3")
    if clean.startswith("01") and len(clean) >= 16 and clean[2:16].isdigit():
        result["format"] = "GS1"
        result["gtin"] = clean[2:16]
        idx = 16
        while idx < len(clean):
            if clean[idx] == "\x1d":
                idx += 1
                continue
            if clean[idx : idx + 2] == "17" and idx + 8 <= len(clean) and clean[idx + 2 : idx + 8].isdigit():
                result["expiry_date"] = _parse_gs1_yymmdd(clean[idx + 2 : idx + 8])
                idx += 8
            elif clean[idx : idx + 2] == "10":
                rest = clean[idx + 2 :]
                sep_pos = rest.find("\x1d")
                if sep_pos != -1:
                    result["batch_number"] = rest[:sep_pos].strip().upper()
                    idx += 2 + sep_pos + 1
                else:
                    # Check if followed by 17YYMMDD or 21... when no GS char
                    m = re.match(r"^([A-Za-z0-9\-/_.]{2,20}?)(?:17(\d{6}))?$", rest)
                    if m and m.group(2) and _parse_gs1_yymmdd(m.group(2)):
                        result["batch_number"] = m.group(1).upper()
                        result["expiry_date"] = _parse_gs1_yymmdd(m.group(2))
                    else:
                        result["batch_number"] = rest.strip().upper()[:50]
                    break
            elif clean[idx : idx + 2] == "21":
                rest = clean[idx + 2 :]
                sep_pos = rest.find("\x1d")
                if sep_pos != -1:
                    result["serial_number"] = rest[:sep_pos].strip()
                    idx += 2 + sep_pos + 1
                else:
                    result["serial_number"] = rest.strip()
                    break
            else:
                break
        result["lookup_code"] = result["gtin"] or result["batch_number"] or raw
        return result

    return result
