"""
Global input validation helpers shared across backend schemas/services and desktop UI forms.
"""
import re
from typing import Optional

INDIAN_MOBILE_LENGTH = 10
INDIAN_MOBILE_REGEX = re.compile(r"^\d{10}$")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOBILE_VALIDATION_ERROR = (
    "Mobile number must be exactly 10 numeric digits (0-9 only, no spaces or special characters)."
)


def sanitize_mobile_digits(raw: Optional[str], max_length: int = INDIAN_MOBILE_LENGTH) -> str:
    """Strip all non-ASCII-digit characters and cap at 10 digits for live UI input filtering."""
    if not raw:
        return ""
    digits = "".join(ch for ch in str(raw) if "0" <= ch <= "9")
    return digits[:max_length]


def validate_indian_mobile(
    value: Optional[str],
    *,
    required: bool = True,
    field_label: str = "Mobile number",
) -> Optional[str]:
    """
    Validate an Indian mobile number strictly:
      - Exactly 10 ASCII numeric digits (0-9)
      - Rejects letters, special characters, '+' prefixes, dashes, and spaces
      - Returns None when optional and empty; raises ValueError with a clear message otherwise.
    """
    if value is None or value == "":
        if required:
            raise ValueError(f"{field_label} is required and must be exactly 10 numeric digits.")
        return None

    raw = str(value)
    if not INDIAN_MOBILE_REGEX.fullmatch(raw):
        raise ValueError(MOBILE_VALIDATION_ERROR)
    return raw


def validate_email_address(
    value: Optional[str],
    *,
    required: bool = False,
    field_label: str = "Email address",
) -> Optional[str]:
    """Validate basic email format; returns trimmed lowercase-ready value or None when optional & empty."""
    if value is None or not str(value).strip():
        if required:
            raise ValueError(f"{field_label} is required.")
        return None
    cleaned = str(value).strip()
    if not EMAIL_REGEX.match(cleaned):
        raise ValueError(f"Invalid {field_label.lower()} format.")
    return cleaned
