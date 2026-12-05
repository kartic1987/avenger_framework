"""Public sector text normalization & citizen PII anonymization built on core.privacy."""

from pathlib import Path
import re
import sys

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.privacy import mask_identifier, redact_pii_text


def normalize_inquiry_text(raw_text: str, channel: str = "Web Portal") -> str:
    """Normalize text or voice transcript timestamps/speaker prefixes into clean citizen text."""
    text = (raw_text or "").strip()
    if not text:
        return ""
    if "voice" in (channel or "").lower():
        # Strip transcript timestamps like [00:14] and filler prefixes like "Caller:" / "Citizen:"
        text = re.sub(r"\[\d{1,2}:\d{2}(?::\d{2})?\]\s*", "", text)
        text = re.sub(r"(?:^|\n)\s*(?:Caller|Citizen|Agent)\s*:\s*", " ", text, flags=re.IGNORECASE)
    return " ".join(text.split())


def anonymize_citizen_text(text: str) -> tuple[str, int]:
    """Redact emails, phone numbers, Aadhaar/PAN, SSNs, and account/case IDs."""
    if not text:
        return "", 0

    cleaned = redact_pii_text(text)
    # Also redact SSNs (123-45-6789) and North American / local 10-digit phone patterns
    cleaned = re.sub(r"\b\d{3}-\d{2}-\d{4}\b", "[REDACTED_SSN]", cleaned)
    cleaned = re.sub(
        r"\b(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}\b",
        "[REDACTED_PHONE]",
        cleaned,
    )
    cleaned = re.sub(
        r"\b([A-Z]{2,4}-\d{5,10})\b",
        lambda m: mask_identifier(m.group(1), visible_tail=4),
        cleaned,
    )

    redaction_count = sum(
        cleaned.count(tag)
        for tag in ("[REDACTED_EMAIL]", "[REDACTED_PHONE]", "[REDACTED_SSN]", "XXXX-XXXX-XXXX", "***")
    )
    if cleaned != text and redaction_count == 0:
        redaction_count = 1
    return cleaned, redaction_count
