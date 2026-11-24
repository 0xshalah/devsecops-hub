import hashlib
import hmac
import time

DEFAULT_MAX_SKEW_SECONDS = 300


class WebhookAuthError(ValueError):
    pass


def sign_ci_webhook(body: bytes, timestamp: int, secret: str) -> str:
    msg = f"{timestamp}.".encode("ascii") + body
    digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_ci_webhook(
    body: bytes,
    signature: str,
    timestamp: int | str,
    secret: str,
    *,
    max_skew_seconds: int = DEFAULT_MAX_SKEW_SECONDS,
    now: int | None = None,
) -> None:
    if not secret or not signature:
        raise WebhookAuthError("Missing webhook secret or signature")
    try:
        ts = int(timestamp)
    except (TypeError, ValueError) as exc:
        raise WebhookAuthError("Invalid webhook timestamp") from exc

    current = int(time.time()) if now is None else now
    if abs(current - ts) > max_skew_seconds:
        raise WebhookAuthError("Webhook timestamp outside allowed replay window")

    expected = sign_ci_webhook(body, ts, secret)
    if not hmac.compare_digest(expected, signature):
        raise WebhookAuthError("Invalid webhook signature")


def verify_github_signature(body: bytes, signature_header: str, secret: str) -> None:
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        raise WebhookAuthError("Missing or malformed GitHub signature header")
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    expected = f"sha256={digest}"
    if not hmac.compare_digest(expected, signature_header):
        raise WebhookAuthError("Invalid GitHub webhook signature")


class DeliveryDeduplicator:
    """TTL-bounded deduplicator for X-GitHub-Delivery and webhook event IDs."""

    def __init__(self, ttl_seconds: int = 3600) -> None:
        self._ttl = ttl_seconds
        self._seen: dict[str, float] = {}

    def _purge(self, now: float) -> None:
        expired = [k for k, exp in self._seen.items() if exp <= now]
        for k in expired:
            del self._seen[k]

    def claim(self, delivery_id: str, *, now: float | None = None) -> bool:
        if not delivery_id:
            raise WebhookAuthError("Missing delivery ID")
        ts = time.monotonic() if now is None else now
        self._purge(ts)
        if delivery_id in self._seen:
            return False
        self._seen[delivery_id] = ts + self._ttl
        return True
