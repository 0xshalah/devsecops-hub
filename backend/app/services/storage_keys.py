import re

from app.core.config import settings

SAFE_STORAGE_SEGMENT = re.compile(r"[^a-zA-Z0-9._-]+")
VALID_STORAGE_PROVIDERS = frozenset({"auto", "local", "s3", "insforge"})


class StorageError(RuntimeError):
    """Sanitized storage error safe to persist or surface without leaking secrets."""


def clean_storage_segment(raw: str, fallback: str) -> str:
    cleaned = SAFE_STORAGE_SEGMENT.sub("-", (raw or "").strip()).strip(".-")
    return cleaned[:96] or fallback


def validate_storage_object_key(key: str) -> str:
    """Reject traversal, encoded traversal, leading slash, backslash, and control characters."""
    raw = (key or "").strip()
    if not raw or raw.startswith("/") or "\\" in raw:
        raise StorageError("Invalid storage object key")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise StorageError("Control characters rejected in storage object key")
    lowered = raw.lower()
    if "%2e" in lowered or "%2f" in lowered or "%5c" in lowered:
        raise StorageError("Encoded path traversal rejected in storage object key")
    segments = [seg for seg in raw.split("/") if seg]
    if not segments or any(seg in {".", ".."} or ".." in seg for seg in segments):
        raise StorageError("Storage path traversal rejected")
    return "/".join(segments)


def validate_storage_provider(provider: str | None = None) -> str:
    raw = (settings.storage_provider if provider is None else provider or "auto").strip().lower()
    if raw not in VALID_STORAGE_PROVIDERS:
        raise ValueError(
            f"Unsupported STORAGE_PROVIDER={raw!r}; expected one of: auto, local, s3, insforge"
        )
    return raw
