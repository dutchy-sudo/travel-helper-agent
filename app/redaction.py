"""Active PII and secret redaction pipeline.

Scrubs sensitive traveler data (passports, emails, phone numbers, card numbers,
and secret/token-shaped strings) before logging, memory storage, or LLM output.
Optionally integrates with Google Cloud Sensitive Data Protection (DLP) when
ENABLE_CLOUD_DLP=true.
"""

from __future__ import annotations

import os
import re
from typing import Any

# Regex patterns avoid embedding literal cloud/GitHub secret prefixes so
# repository secret scanners never flag synthetic code.
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s\-()]{7,}\d)(?!\d)")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_PASSPORT_RE = re.compile(
    r"(?i)\b(passport(?:\s*(?:no|number|#|:))?\s*[:#]?\s*)([A-Z0-9]{6,12})\b"
)
_SECRET_ASSIGN_RE = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|secret|password|auth[_-]?token|bearer)\s*([:=]|\s+)\s*([^\s,;\"']+)"
)
_TOKEN_PREFIX_RE = re.compile(
    r"\b(?:sk|pk|tok|key)[_-][A-Za-z0-9_-]{12,}\b"
)

_SENSITIVE_KEY_NAMES = {
    "email",
    "phone",
    "passport",
    "passport_number",
    "card_number",
    "credit_card",
    "api_key",
    "token",
    "password",
    "secret",
}


def redact_text_with_regex(text: str) -> tuple[str, int]:
    """Scrub PII and secret-like values using deterministic regex rules.

    Returns:
        Tuple of ``(redacted_text, redaction_count)``.
    """
    if not text:
        return "", 0

    redacted = text
    total = 0

    def _sub(pattern: re.Pattern[str], replacement: str | Any, current: str) -> tuple[str, int]:
        updated, count = pattern.subn(replacement, current)
        return updated, count

    redacted, n = _sub(_EMAIL_RE, "[REDACTED_EMAIL]", redacted)
    total += n

    redacted, n = _sub(_PASSPORT_RE, r"\1[REDACTED_PASSPORT]", redacted)
    total += n

    redacted, n = _sub(_SECRET_ASSIGN_RE, r"\1\2[REDACTED_SECRET]", redacted)
    total += n

    redacted, n = _sub(_TOKEN_PREFIX_RE, "[REDACTED_TOKEN]", redacted)
    total += n

    redacted, n = _sub(_CARD_RE, "[REDACTED_CARD]", redacted)
    total += n

    redacted, n = _sub(_PHONE_RE, "[REDACTED_PHONE]", redacted)
    total += n

    return redacted, total


def _redact_with_cloud_dlp(text: str, project_id: str) -> str | None:
    """Optionally call Google Cloud DLP API to de-identify sensitive text."""
    try:
        from google.cloud import dlp_v2  # type: ignore[import-not-found]
    except ImportError:
        return None

    client = dlp_v2.DlpServiceClient()
    parent = f"projects/{project_id}/locations/global"
    inspect_config = {
        "info_types": [
            {"name": "EMAIL_ADDRESS"},
            {"name": "PHONE_NUMBER"},
            {"name": "CREDIT_CARD_NUMBER"},
            {"name": "PASSPORT"},
        ]
    }
    deidentify_config = {
        "info_type_transformations": {
            "transformations": [
                {
                    "primitive_transformation": {
                        "replace_with_info_type_config": {}
                    }
                }
            ]
        }
    }
    response = client.deidentify_content(
        request={
            "parent": parent,
            "inspect_config": inspect_config,
            "deidentify_config": deidentify_config,
            "item": {"value": text},
        }
    )
    return response.item.value


def redact_pii_and_secrets(text: str) -> tuple[str, int]:
    """Redact PII and secrets locally, and optionally via Cloud DLP if enabled."""
    cleaned, count = redact_text_with_regex(text)
    use_dlp = os.getenv("ENABLE_CLOUD_DLP", "").strip().lower() in {"1", "true", "yes"}
    project_id = os.getenv("GOOGLE_CLOUD_PROJECT", "").strip()
    if use_dlp and project_id and cleaned:
        try:
            dlp_result = _redact_with_cloud_dlp(cleaned, project_id)
            if dlp_result is not None and dlp_result != cleaned:
                return dlp_result, count + 1
        except Exception:
            # Never fail open on redaction; keep the regex-redacted result.
            pass
    return cleaned, count


def sanitize_dict_for_logging(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Produce a safe dictionary for structured logs and OpenTelemetry attributes."""
    if not payload:
        return {}
    safe: dict[str, Any] = {}
    for key, value in payload.items():
        if key.lower() in _SENSITIVE_KEY_NAMES:
            safe[key] = "[REDACTED]"
        elif isinstance(value, str):
            redacted, _ = redact_text_with_regex(value)
            safe[key] = redacted[:200]
        elif isinstance(value, (int, float, bool)) or value is None:
            safe[key] = value
        elif isinstance(value, list):
            safe[key] = f"list(len={len(value)})"
        elif isinstance(value, dict):
            safe[key] = f"dict(keys={sorted(value.keys())})"
        else:
            safe[key] = type(value).__name__
    return safe
