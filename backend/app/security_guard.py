"""Shared detection for genuinely sensitive banking/authentication credentials.

Unlike Aadhaar/civic identity fields (which citizens routinely enter on forms or read
from ID cards), secrets such as Debit/ATM/UPI PINs, CVVs, OTPs, and passwords must
never be requested, stored, extracted, or entered into forms.

Carefully distinguishes banking PINs from harmless postal PIN codes ("PIN Code",
"Pincode", "Postal PIN") so citizen address collection works uninterrupted.
"""

from __future__ import annotations

import re

_POSTAL_PIN_WHITELIST_RE = re.compile(
    r"(?:\b(?:postal|area|zip|residence|residential|permanent|present|current|correspondence|address)\s*pin(?:\s*(?:code|no\.?|number))?\b|\bpincodes?\b|\bpin\s*codes?\b|పిన్\s*కోడ్|पिन\s*कोड)",
    re.IGNORECASE,
)

_SENSITIVE_CREDENTIAL_RE = re.compile(
    r"("
    r"\b(?:debit|credit|atm|upi|bank|card|wallet|secret|security|login|transaction|m[-\s]?|t[-\s]?)\s*(?:card\s*)?pin\b"
    r"|\bpin\s*(?:no\.?|number)\b"
    r"|\b(?:cvv2?|cvc2?|card\s+(?:security|verification)\s+code)\b"
    r"|\b(?:password|pass\s*code|passphrase|secret\s+key|secret\s+code|net[-\s]?banking\s+password|login\s+password|transaction\s+password)\b"
    r"|\b(?:otp|one[-\s]?time\s+password)\b"
    r"|డెబిట్\s*పిన్|ఏటీఎం\s*పిన్|యూపీఐ\s*పిన్|పిన్\s*నంబర్|పాస్[\u200c\s]*వర్డ్|ఓటీపీ"
    r"|डेबिट\s*पिन|एटीएम\s*पिन|यूपीआई\s*पिन|पिन\s*नंबर|पासवर्ड|ओटीपी|गुप्त\s*(?:कोड|पिन)"
    r")",
    re.IGNORECASE,
)

SENSITIVE_FILENAME_RE = re.compile(
    r"(?:debit[-_]?pin|credit[-_]?pin|atm[-_]?pin|upi[-_]?pin|m[-_]?pin|t[-_]?pin|password|passcode|passphrase|cvv|cvc|secret[-_]?key|otp[-_]?code)",
    re.IGNORECASE,
)

_SENSITIVE_WARNINGS: dict[str, str] = {
    "en-IN": (
        "Security flag: Do not share, upload, or enter sensitive credentials such as "
        "Debit/ATM/UPI PINs, CVV, OTP, or passwords."
    ),
    "te-IN": (
        "భద్రతా హెచ్చరిక: దయచేసి డెబిట్/ఏటీఎం/యూపీఐ పిన్ నంబర్లు, CVV, OTP లేదా పాస్‌వర్డ్‌లను "
        "చెప్పవద్దు, అప్‌లోడ్ చేయవద్దు లేదా ఫారంలో నమోదు చేయవద్దు."
    ),
    "hi-IN": (
        "सुरक्षा चेतावनी: कृपया डेबिट/एटीएम/यूपीआई पिन, CVV, OTP या पासवर्ड जैसी संवेदनशील "
        "जानकारी न बोलें, न अपलोड करें और न ही फॉर्म में भरें।"
    ),
}


def detect_sensitive_credential(text: str | None) -> str | None:
    """Return the matched credential keyword if sensitive banking/auth secret context is found."""
    if not text or not text.strip():
        return None
    scrubbed = _POSTAL_PIN_WHITELIST_RE.sub(" ", text)
    match = _SENSITIVE_CREDENTIAL_RE.search(scrubbed)
    if match:
        return match.group(1).strip()
    return None


def is_sensitive_credential_filename(filename: str | None) -> bool:
    """Advisory check for filenames overtly naming PINs, CVV, OTP, or passwords."""
    if not filename:
        return False
    return bool(SENSITIVE_FILENAME_RE.search(filename))


def get_sensitive_warning(language_code: str) -> str:
    """Return a concise localized warning when a sensitive credential is flagged."""
    return _SENSITIVE_WARNINGS.get(language_code, _SENSITIVE_WARNINGS["en-IN"])
