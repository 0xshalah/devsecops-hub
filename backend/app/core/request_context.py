"""Request context, structured access logging, and HTTP observation middleware."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import os
import re
import threading
import time
from typing import Any
from uuid import uuid4

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.metrics import add_gauge, inc_counter, normalize_route, record_request
from app.core.pii_redaction import redact_pii, redact_value
from app.core.tracing import finish_trace, format_traceparent, start_trace

REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
LOG_CTX_KEY = "dsh.log_ctx"
_MAINTENANCE_ALLOWED_PREFIXES = (
    "/health",
    "/metrics",
    "/api/v1/status",
    "/api/v1/health",
    "/api/v1/auth",
    "/api/v1/ingest",
    "/api/v1/webhooks",
    "/api/v1/cron",
)
_BACKPRESSURE_EXEMPT_PREFIXES = (
    "/health",
    "/metrics",
    "/api/v1/status",
    "/api/v1/health",
)
_IN_FLIGHT_LOCK = threading.Lock()
_IN_FLIGHT_COUNT = 0

access_logger = logging.getLogger("app.access")


def set_in_flight_for_test(value: int) -> None:
    global _IN_FLIGHT_COUNT
    with _IN_FLIGHT_LOCK:
        _IN_FLIGHT_COUNT = max(0, int(value))


class JsonLogFormatter(logging.Formatter):
    """Formats structured access logs as single-line JSON without secrets or PII."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact_pii(record.getMessage()),
        }
        dsh_fields = getattr(record, "dsh", None)
        if isinstance(dsh_fields, dict):
            payload.update(redact_value(dsh_fields))
        return json.dumps(payload, separators=(",", ":"), default=str)


def configure_access_logging() -> None:
    """Attach a JSON stream handler to app.access once."""
    access_logger.setLevel(logging.INFO)
    for existing in access_logger.handlers:
        if getattr(existing, "_dsh_access_handler", False):
            return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    setattr(handler, "_dsh_access_handler", True)
    access_logger.addHandler(handler)
    access_logger.propagate = True


def resolve_request_id(request: Request) -> str:
    raw = (request.headers.get("x-request-id") or "").strip()
    if raw and REQUEST_ID_RE.fullmatch(raw):
        return raw
    return uuid4().hex


def bind_auth(request: Request, workspace_id: str | None, actor_type: str) -> None:
    ctx = request.scope.get(LOG_CTX_KEY)
    if isinstance(ctx, dict):
        ctx["workspace_id"] = workspace_id
        ctx["actor_type"] = actor_type


def bind_rate_limit(request: Request, limit: int, remaining: int) -> None:
    ctx = request.scope.get(LOG_CTX_KEY)
    if isinstance(ctx, dict):
        ctx["rate_limit"] = (limit, remaining)


def _emit_access_log(
    *,
    log_ctx: dict[str, Any],
    method: str,
    route: str,
    status: int,
    duration_ms: float,
) -> None:
    payload = {
        "request_id": log_ctx.get("request_id"),
        "trace_id": log_ctx.get("trace_id"),
        "method": method,
        "route": route,
        "status": status,
        "duration_ms": duration_ms,
        "workspace_id": log_ctx.get("workspace_id"),
        "actor_type": log_ctx.get("actor_type", "anonymous"),
    }
    access_logger.info("http_request", extra={"dsh": payload})


async def observe_request(request: Request, call_next: Any) -> Any:
    request_id = resolve_request_id(request)
    trace, trace_token = start_trace(
        method=request.method,
        route=normalize_route(request),
        traceparent=request.headers.get("traceparent"),
    )
    log_ctx: dict[str, Any] = {
        "request_id": request_id,
        "trace_id": trace.trace_id,
        "traceparent": format_traceparent(trace),
        "workspace_id": None,
        "actor_type": "anonymous",
    }
    request.scope[LOG_CTX_KEY] = log_ctx
    start = time.perf_counter()
    exempt_backpressure = request.url.path.startswith(_BACKPRESSURE_EXEMPT_PREFIXES)
    max_in_flight = int(settings.max_in_flight_requests)
    overloaded = False
    global _IN_FLIGHT_COUNT
    with _IN_FLIGHT_LOCK:
        if not exempt_backpressure and max_in_flight > 0 and _IN_FLIGHT_COUNT >= max_in_flight:
            overloaded = True
        else:
            _IN_FLIGHT_COUNT += 1
    if overloaded:
        inc_counter("rate_limit_rejections_total", scope="backpressure")
        response = JSONResponse(
            status_code=503,
            content={"detail": "Server busy; retry shortly", "request_id": request_id},
            headers={"Retry-After": "5", "X-Request-ID": request_id, "traceparent": format_traceparent(trace)},
        )
        elapsed = time.perf_counter() - start
        dur_ms = round(elapsed * 1000.0, 2)
        route = normalize_route(request)
        finish_trace(trace, trace_token, workspace_id=None, route=route, status=503, duration_ms=dur_ms)
        record_request(method=request.method, route=route, status=503, duration_seconds=elapsed)
        _emit_access_log(log_ctx=log_ctx, method=request.method, route=route, status=503, duration_ms=dur_ms)
        return response

    add_gauge("http_requests_in_flight", 1.0)
    try:
        if (
            settings.maintenance_mode
            and request.method not in {"GET", "HEAD", "OPTIONS"}
            and not request.url.path.startswith(_MAINTENANCE_ALLOWED_PREFIXES)
        ):
            response = JSONResponse(
                status_code=503,
                content={"detail": "Maintenance mode is active", "request_id": request_id},
                headers={"Retry-After": "60"},
            )
        else:
            response = await call_next(request)
    except Exception:
        elapsed = time.perf_counter() - start
        dur_ms = round(elapsed * 1000.0, 2)
        route = normalize_route(request)
        finish_trace(
            trace,
            trace_token,
            workspace_id=log_ctx.get("workspace_id"),
            route=route,
            status=500,
            duration_ms=dur_ms,
        )
        record_request(
            method=request.method,
            route=route,
            status=500,
            duration_seconds=elapsed,
        )
        _emit_access_log(
            log_ctx=log_ctx,
            method=request.method,
            route=route,
            status=500,
            duration_ms=dur_ms,
        )
        raise
    finally:
        with _IN_FLIGHT_LOCK:
            _IN_FLIGHT_COUNT = max(0, _IN_FLIGHT_COUNT - 1)
        add_gauge("http_requests_in_flight", -1.0)

    elapsed = time.perf_counter() - start
    dur_ms = round(elapsed * 1000.0, 2)
    route = normalize_route(request)
    finish_trace(
        trace,
        trace_token,
        workspace_id=log_ctx.get("workspace_id"),
        route=route,
        status=response.status_code,
        duration_ms=dur_ms,
    )
    record_request(
        method=request.method,
        route=route,
        status=response.status_code,
        duration_seconds=elapsed,
    )
    _emit_access_log(
        log_ctx=log_ctx,
        method=request.method,
        route=route,
        status=response.status_code,
        duration_ms=dur_ms,
    )
    response.headers["X-Request-ID"] = request_id
    response.headers["traceparent"] = format_traceparent(trace)
    rl = log_ctx.get("rate_limit")
    if isinstance(rl, tuple) and len(rl) == 2 and "x-ratelimit-limit" not in response.headers:
        response.headers["X-RateLimit-Limit"] = str(rl[0])
        response.headers["X-RateLimit-Remaining"] = str(rl[1])
    existing_timing = response.headers.get("server-timing")
    metric = f"app;dur={dur_ms}"
    response.headers["Server-Timing"] = f"{existing_timing}, {metric}" if existing_timing else metric
    region = os.getenv("VERCEL_REGION")
    if region:
        response.headers["X-Backend-Region"] = region
    return response
