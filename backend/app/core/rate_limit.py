"""Per-tenant and per-token sliding-window API rate limiter."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import threading
import time

from fastapi import HTTPException

from app.core.config import settings
from app.core.metrics import inc_counter


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class SlidingWindowRateLimiter:
    """In-process sliding-window limiter keyed by (scope, identifier)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def check(self, *, scope: str, key: str, limit: int, window_seconds: int) -> RateLimitDecision:
        if limit <= 0 or window_seconds <= 0:
            return RateLimitDecision(allowed=True, limit=max(limit, 0), remaining=max(limit, 0), retry_after_seconds=0)
        now = time.monotonic()
        cutoff = now - float(window_seconds)
        bucket_key = (scope, key)
        with self._lock:
            entries = self._buckets.get(bucket_key)
            if entries is None:
                entries = deque()
                self._buckets[bucket_key] = entries
            while entries and entries[0] <= cutoff:
                entries.popleft()
            if len(entries) >= limit:
                oldest = entries[0]
                retry_after = max(1, int(math.ceil(oldest + float(window_seconds) - now)))
                return RateLimitDecision(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    retry_after_seconds=retry_after,
                )
            entries.append(now)
            remaining = max(0, limit - len(entries))
            return RateLimitDecision(
                allowed=True,
                limit=limit,
                remaining=remaining,
                retry_after_seconds=0,
            )


api_rate_limiter = SlidingWindowRateLimiter()


def enforce_api_rate_limit(
    *,
    workspace_id: str,
    token_id: str | None = None,
    token_limit_override: int | None = None,
) -> RateLimitDecision | None:
    if not settings.api_rate_limit_enabled:
        return None
    window = max(1, int(settings.api_rate_limit_window_seconds))

    if token_id:
        tok_limit = int(token_limit_override or settings.token_rate_limit_requests)
        tok_decision = api_rate_limiter.check(
            scope="token", key=token_id, limit=tok_limit, window_seconds=window
        )
        if not tok_decision.allowed:
            inc_counter("rate_limit_rejections_total", scope="token")
            raise HTTPException(
                status_code=429,
                detail="API token rate limit exceeded",
                headers={
                    "Retry-After": str(tok_decision.retry_after_seconds),
                    "X-RateLimit-Limit": str(tok_decision.limit),
                    "X-RateLimit-Remaining": "0",
                },
            )

    tenant_limit = int(settings.tenant_rate_limit_requests)
    tenant_decision = api_rate_limiter.check(
        scope="tenant", key=workspace_id, limit=tenant_limit, window_seconds=window
    )
    if not tenant_decision.allowed:
        inc_counter("rate_limit_rejections_total", scope="tenant")
        raise HTTPException(
            status_code=429,
            detail="Workspace rate limit exceeded",
            headers={
                "Retry-After": str(tenant_decision.retry_after_seconds),
                "X-RateLimit-Limit": str(tenant_decision.limit),
                "X-RateLimit-Remaining": "0",
            },
        )
    return tenant_decision


def enforce_provider_rate_limit(
    *,
    workspace_id: str,
    provider: str,
    limit_override: int | None = None,
) -> RateLimitDecision | None:
    if not settings.api_rate_limit_enabled:
        return None
    normalized = (provider or "unknown").strip().lower()
    limit = int(limit_override or settings.provider_rate_limit_requests)
    window = max(1, int(settings.provider_rate_limit_window_seconds))
    decision = api_rate_limiter.check(
        scope="provider",
        key=f"{workspace_id}:{normalized}",
        limit=limit,
        window_seconds=window,
    )
    if not decision.allowed:
        inc_counter("rate_limit_rejections_total", scope="provider", provider=normalized)
        raise HTTPException(
            status_code=429,
            detail=f"Provider '{normalized}' rate limit exceeded",
            headers={
                "Retry-After": str(decision.retry_after_seconds),
                "X-RateLimit-Limit": str(decision.limit),
                "X-RateLimit-Remaining": "0",
            },
        )
    return decision
