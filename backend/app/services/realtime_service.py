"""Transactional outbox emitter and retention cleanup for self-hosted realtime events."""

import asyncio
from datetime import datetime, timedelta, timezone
import json
import logging
import re
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, event as sa_event, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.pii_redaction import redact_pii
from app.models.domain import RealtimeEvent
from app.services.realtime_hub import realtime_hub

logger = logging.getLogger(__name__)

VALID_REALTIME_EVENT_TYPES = frozenset(
    {
        "scan_run.created",
        "scan_run.updated",
        "scan_run.completed",
        "finding.created",
        "finding.updated",
        "finding.triaged",
        "notification.created",
        "service.created",
        "service.updated",
        "overview.changed",
        "build.queued",
        "build.started",
        "build.stage",
        "build.log",
        "build.completed",
        "build.stopped",
        "build.artifact",
    }
)

_FORBIDDEN_PAYLOAD_KEYS = frozenset(
    {
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "password",
        "passwd",
        "api_key",
        "apikey",
        "authorization",
        "cookie",
        "cookies",
        "credential",
        "credentials",
        "crumb",
        "build_url",
        "queue_url",
        "sarif",
        "raw_sarif",
        "sbom",
        "raw_sbom",
        "raw_log",
        "console_log",
        "email",
        "actor_email",
        "user_email",
    }
)
_SECRET_VALUE_RE = re.compile(
    r"(?i)(?:bearer\s+[A-Za-z0-9._~+/=-]{8,}|basic\s+[A-Za-z0-9+/=]{8,}|dsh_(?:mcp|sa)_[A-Za-z0-9._-]{8,}|ghp_[A-Za-z0-9]{16,})"
)
_MAX_PAYLOAD_JSON_BYTES = 8192
_SESSION_PENDING_KEY = "_pending_realtime_events"
_SESSION_HOOKED_KEY = "_realtime_hooks_installed"
_SQLITE_SEQ_LOCK = asyncio.Lock()
_SQLITE_SEQ_HIGHWATER = 0


def _sanitize_value(value: Any, *, depth: int = 0) -> Any:
    if depth > 4:
        return None
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        cleaned = _SECRET_VALUE_RE.sub("[REDACTED]", redact_pii(value))
        return cleaned[:500]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if key_str.lower() in _FORBIDDEN_PAYLOAD_KEYS:
                continue
            out[key_str[:80]] = _sanitize_value(v, depth=depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(item, depth=depth + 1) for item in value[:50]]
    return str(value)[:200]


def sanitize_realtime_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Strip secrets, PII, raw blobs, and cap serialized payload size."""
    if not isinstance(payload, dict):
        return {}
    cleaned = _sanitize_value(payload, depth=0)
    assert isinstance(cleaned, dict)
    encoded = json.dumps(cleaned, default=str).encode("utf-8")
    if len(encoded) <= _MAX_PAYLOAD_JSON_BYTES:
        return cleaned
    trimmed: dict[str, Any] = {}
    for key in ("id", "service_id", "service_name", "status", "result", "severity", "event_type"):
        if key in cleaned:
            trimmed[key] = cleaned[key]
    trimmed["_truncated"] = True
    return trimmed


def serialize_realtime_event(row: RealtimeEvent) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "sequence": int(row.sequence),
        "workspace_id": str(row.workspace_id),
        "event_type": row.event_type,
        "resource_type": row.resource_type,
        "resource_id": row.resource_id,
        "payload": dict(row.payload or {}),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _install_session_hooks(db: AsyncSession) -> None:
    sync_sess = db.sync_session
    if sync_sess.info.get(_SESSION_HOOKED_KEY):
        return
    sync_sess.info[_SESSION_HOOKED_KEY] = True

    def _on_after_commit(session: Any) -> None:
        pending: list[RealtimeEvent] = session.info.pop(_SESSION_PENDING_KEY, [])
        if not pending:
            return
        max_seq = 0
        for row in pending:
            try:
                evt = serialize_realtime_event(row)
                if evt["sequence"] > max_seq:
                    max_seq = evt["sequence"]
                realtime_hub.publish(evt)
            except Exception as exc:
                logger.debug("Post-commit realtime publish failed: %s", type(exc).__name__)
        if max_seq > 0:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(realtime_hub.notify_postgres(max_seq))
            except RuntimeError:
                pass

    def _on_after_rollback(session: Any) -> None:
        session.info.pop(_SESSION_PENDING_KEY, None)

    sa_event.listen(sync_sess, "after_commit", _on_after_commit)
    sa_event.listen(sync_sess, "after_rollback", _on_after_rollback)


def _is_sqlite(db: AsyncSession) -> bool:
    bind = db.sync_session.get_bind()
    return bind is not None and bind.dialect.name == "sqlite"


async def _next_sqlite_sequence(db: AsyncSession) -> int:
    global _SQLITE_SEQ_HIGHWATER
    async with _SQLITE_SEQ_LOCK:
        db_max = (await db.execute(select(func.max(RealtimeEvent.sequence)))).scalar_one_or_none() or 0
        nxt = max(_SQLITE_SEQ_HIGHWATER, int(db_max)) + 1
        _SQLITE_SEQ_HIGHWATER = nxt
        return nxt


async def emit_realtime_event(
    db: AsyncSession,
    *,
    workspace_id: str,
    event_type: str,
    resource_type: str,
    resource_id: str | None,
    payload: dict[str, Any] | None = None,
) -> RealtimeEvent:
    """Insert an event into realtime_events in the caller's active transaction.

    Never commits here. Events are published to RealtimeHub ONLY after the caller commits;
    rolling back discards them cleanly.
    """
    if event_type not in VALID_REALTIME_EVENT_TYPES:
        raise ValueError(f"Unsupported realtime event_type: {event_type}")

    _install_session_hooks(db)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=max(1, settings.realtime_event_retention_hours))
    safe_payload = sanitize_realtime_payload(payload)

    kwargs: dict[str, Any] = {
        "id": str(uuid4()),
        "workspace_id": workspace_id,
        "event_type": event_type,
        "resource_type": resource_type,
        "resource_id": str(resource_id) if resource_id is not None else None,
        "payload": safe_payload,
        "created_at": now,
        "expires_at": expires,
    }
    if _is_sqlite(db):
        kwargs["sequence"] = await _next_sqlite_sequence(db)

    row = RealtimeEvent(**kwargs)
    db.add(row)
    await db.flush()
    pending = db.sync_session.info.setdefault(_SESSION_PENDING_KEY, [])
    pending.append(row)
    return row


async def emit_many(db: AsyncSession, events: list[dict[str, Any]]) -> list[RealtimeEvent]:
    """Batch-insert multiple realtime events inside the caller's active transaction."""
    created: list[RealtimeEvent] = []
    for item in events:
        row = await emit_realtime_event(
            db,
            workspace_id=str(item["workspace_id"]),
            event_type=str(item["event_type"]),
            resource_type=str(item["resource_type"]),
            resource_id=item.get("resource_id"),
            payload=item.get("payload"),
        )
        created.append(row)
    return created


async def cleanup_expired_realtime_events(db: AsyncSession, *, now: datetime | None = None) -> int:
    """Delete expired realtime_events rows past expires_at. Does not commit."""
    cutoff = now or datetime.now(timezone.utc)
    if _is_sqlite(db) and cutoff.tzinfo is not None:
        cutoff = cutoff.replace(tzinfo=None)
    res = await db.execute(
        delete(RealtimeEvent).where(RealtimeEvent.expires_at < cutoff).execution_options(synchronize_session=False)
    )
    return int(res.rowcount or 0)
