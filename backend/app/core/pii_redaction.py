"""Centralized PII and secret redaction for structured logs, evidence exports, and notifications."""

from __future__ import annotations

import re
from typing import Any

_SECRET_RE = re.compile(
    r"(?:Bearer\s+)?(?:dsh_(?:mcp|sa|scim)_[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9]{12,}|glpat-[A-Za-z0-9_-]{12,}|AKIA[0-9A-Z]{16}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"
)
# Match email addresses while avoiding SBOM PURLs (`pkg:npm/foo@1.2.3`) and git refs (`@refs/heads/main`)
_EMAIL_RE = re.compile(
    r"(?<![/:])\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}\b"
)
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PHONE_RE = re.compile(r"(?<!\w)\+\d{1,3}[\s.-]?\(?\d{2,4}\)?[\s.-]?\d{3,4}[\s.-]?\d{3,4}\b")


def redact_pii(text: str) -> str:
    if not text:
        return text
    out = _SECRET_RE.sub("[redacted-secret]", text)
    out = _EMAIL_RE.sub("[redacted-email]", out)
    out = _SSN_RE.sub("[redacted-id]", out)
    out = _PHONE_RE.sub("[redacted-phone]", out)
    return out


def redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_pii(value)
    if isinstance(value, dict):
        return {k: redact_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(v) for v in value]
    return value
