"""GDPR session anonymization & consent enforcement built on core.privacy."""

from pathlib import Path
import sys
from typing import Any

_PARENT_ROOT = Path(__file__).resolve().parents[2]
if str(_PARENT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PARENT_ROOT))

from core.privacy import mask_dict_fields, mask_identifier, redact_pii_text


def anonymize_customer_session(
    profile: dict[str, Any],
    viewed_skus: list[str] | None = None,
    cart_skus: list[str] | None = None,
    gdpr_consent: bool = True,
) -> dict[str, Any]:
    """Strip personal identifiers and enforce GDPR consent before storage or LLM calls."""
    masked_dict = mask_dict_fields(
        {
            "customer_id": profile.get("customer_id", "GUEST"),
            "email": profile.get("email", ""),
            "phone_last4": profile.get("phone", ""),
        },
        sensitive_keys={"customer_id", "phone_last4"},
    )
    masked_email = redact_pii_text(profile.get("email", ""))
    masked_note = redact_pii_text(profile.get("raw_note", ""))
    session_token = f"ANON-{mask_identifier(profile.get('customer_id', '0000'), visible_tail=4)}"

    if not gdpr_consent:
        return {
            "session_token": session_token,
            "gdpr_consent": False,
            "masked_email": "[CONSENT_WITHHELD]",
            "masked_phone": "[CONSENT_WITHHELD]",
            "city_region": "Redacted",
            "preferred_categories": [],
            "budget_max_inr": int(profile.get("budget_max_inr") or 6000),
            "past_purchases": [],
            "viewed_skus": list(viewed_skus or [])[-4:],
            "cart_skus": list(cart_skus or []),
            "anonymized_note": "GDPR behavioral tracking disabled; using live session items only.",
            "raw_fields_masked": masked_dict,
        }

    return {
        "session_token": session_token,
        "gdpr_consent": True,
        "masked_email": masked_email or "Not provided",
        "masked_phone": redact_pii_text(profile.get("phone", "")) or "Not provided",
        "city_region": str(profile.get("city") or "India"),
        "preferred_categories": list(profile.get("preferred_categories") or []),
        "budget_max_inr": int(profile.get("budget_max_inr") or 6000),
        "past_purchases": list(profile.get("past_purchases") or []),
        "viewed_skus": list(viewed_skus or [])[-6:],
        "cart_skus": list(cart_skus or []),
        "anonymized_note": masked_note,
        "raw_fields_masked": masked_dict,
    }
