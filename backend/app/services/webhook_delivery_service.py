"""Webhook delivery store, retry backoff, DLQ dead_letter, and replay service (N2)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ssrf import SSRFBlockedError, safe_request, validate_connector_url
from app.models.domain import WebhookOutboxDelivery
from app.services.audit_service import append_audit_log
from app.services.settings_service import get_or_create_workspace_settings, utcnow


def serialize_delivery(row: WebhookOutboxDelivery) -> dict[str, Any]:
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "connector_id": row.connector_id,
        "direction": row.direction,
        "provider": row.provider,
        "event_type": row.event_type,
        "target_url": row.target_url,
        "payload": row.payload_json or {},
        "status": row.status,
        "attempt_count": row.attempt_count,
        "max_attempts": row.max_attempts,
        "last_status_code": row.last_status_code,
        "last_error": row.last_error,
        "next_attempt_at": row.next_attempt_at.isoformat() if row.next_attempt_at else None,
        "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _allow_http_for_target(target_url: str, allow_private_hosts: list[str]) -> bool:
    parsed = urlparse(target_url)
    if parsed.scheme != "http":
        return False
    host = (parsed.hostname or "").lower()
    allowed = {entry.strip().lower().split(":")[0] for entry in allow_private_hosts if entry.strip()}
    return host in allowed


async def enqueue_webhook_delivery(
    db: AsyncSession,
    *,
    workspace_id: str,
    provider: str,
    event_type: str,
    target_url: str,
    payload: dict[str, Any],
    connector_id: str | None = None,
    max_attempts: int = 3,
    actor_id: str | None = None,
    actor_email: str = "system",
) -> WebhookOutboxDelivery:
    ws_settings = await get_or_create_workspace_settings(db, workspace_id)
    allow_hosts = list(ws_settings.allow_private_connector_hosts or [])
    allow_http = _allow_http_for_target(target_url, allow_hosts)
    try:
        validate_connector_url(target_url, allow_private_hosts=allow_hosts, allow_http=allow_http)
    except SSRFBlockedError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    now = utcnow()
    row = WebhookOutboxDelivery(
        id=str(uuid4()),
        workspace_id=workspace_id,
        connector_id=connector_id,
        direction="outbound",
        provider=provider.strip().lower(),
        event_type=event_type.strip(),
        target_url=target_url.strip(),
        payload_json=payload,
        status="queued",
        attempt_count=0,
        max_attempts=max(1, min(10, int(max_attempts))),
        next_attempt_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="webhook_delivery.enqueued",
        resource_type="webhook_delivery",
        resource_id=row.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": row.provider, "event_type": row.event_type, "max_attempts": row.max_attempts},
    )
    await db.commit()
    await db.refresh(row)
    return row


async def attempt_webhook_delivery(
    db: AsyncSession,
    row: WebhookOutboxDelivery,
    *,
    allow_private_hosts: list[str],
    actor_id: str | None = None,
    actor_email: str = "system:webhook-worker",
    timeout: float = 5.0,
) -> WebhookOutboxDelivery:
    now = utcnow()
    row.attempt_count += 1
    row.updated_at = now
    allow_http = _allow_http_for_target(row.target_url, allow_private_hosts)

    status_code: int | None = None
    error_message: str | None = None
    try:
        resp = await safe_request(
            "POST",
            row.target_url,
            allow_private_hosts=allow_private_hosts,
            allow_http=allow_http,
            timeout=timeout,
            headers={"X-DSH-Delivery-Id": row.id, "X-DSH-Event": row.event_type},
            json=row.payload_json or {},
        )
        status_code = resp.status_code
        if 200 <= resp.status_code < 300:
            row.status = "delivered"
            row.last_status_code = resp.status_code
            row.last_error = None
            row.delivered_at = now
            append_audit_log(
                db,
                workspace_id=row.workspace_id,
                action="webhook_delivery.delivered",
                resource_type="webhook_delivery",
                resource_id=row.id,
                actor_id=actor_id,
                actor_email=actor_email,
                metadata={"attempt": row.attempt_count, "status_code": resp.status_code},
            )
            return row
        error_message = f"HTTP {resp.status_code}"
    except Exception as exc:
        error_message = f"{type(exc).__name__}: {str(exc)[:180]}"

    row.last_status_code = status_code
    row.last_error = error_message
    if row.attempt_count >= row.max_attempts:
        row.status = "dead_letter"
        append_audit_log(
            db,
            workspace_id=row.workspace_id,
            action="webhook_delivery.dead_lettered",
            resource_type="webhook_delivery",
            resource_id=row.id,
            actor_id=actor_id,
            actor_email=actor_email,
            metadata={"attempt": row.attempt_count, "status_code": status_code, "error": error_message},
        )
    else:
        row.status = "failed"
        delay_seconds = min(300, 2 ** row.attempt_count)
        row.next_attempt_at = now + timedelta(seconds=delay_seconds)
        append_audit_log(
            db,
            workspace_id=row.workspace_id,
            action="webhook_delivery.retry_scheduled",
            resource_type="webhook_delivery",
            resource_id=row.id,
            actor_id=actor_id,
            actor_email=actor_email,
            metadata={
                "attempt": row.attempt_count,
                "status_code": status_code,
                "delay_seconds": delay_seconds,
            },
        )
    return row


async def process_due_deliveries(
    db: AsyncSession,
    *,
    workspace_id: str,
    limit: int = 20,
    force: bool = False,
    actor_id: str | None = None,
    actor_email: str = "system:webhook-worker",
) -> list[WebhookOutboxDelivery]:
    ws_settings = await get_or_create_workspace_settings(db, workspace_id)
    allow_hosts = list(ws_settings.allow_private_connector_hosts or [])
    now = utcnow()
    stmt = (
        select(WebhookOutboxDelivery)
        .where(
            WebhookOutboxDelivery.workspace_id == workspace_id,
            WebhookOutboxDelivery.status.in_(["queued", "failed"]),
        )
        .order_by(WebhookOutboxDelivery.created_at.asc())
        .limit(max(1, min(100, limit)))
    )
    if not force:
        stmt = stmt.where(WebhookOutboxDelivery.next_attempt_at <= now)
    rows = list((await db.execute(stmt)).scalars().all())
    for row in rows:
        await attempt_webhook_delivery(
            db,
            row,
            allow_private_hosts=allow_hosts,
            actor_id=actor_id,
            actor_email=actor_email,
        )
    await db.commit()
    return rows


async def replay_webhook_delivery(
    db: AsyncSession,
    *,
    workspace_id: str,
    delivery_id: str,
    actor_id: str | None = None,
    actor_email: str = "system",
    execute_now: bool = True,
) -> WebhookOutboxDelivery:
    row = (
        await db.execute(
            select(WebhookOutboxDelivery).where(
                WebhookOutboxDelivery.id == delivery_id,
                WebhookOutboxDelivery.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Webhook delivery not found")

    now = utcnow()
    row.status = "queued"
    row.attempt_count = 0
    row.last_error = None
    row.next_attempt_at = now
    row.updated_at = now
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="webhook_delivery.replayed",
        resource_type="webhook_delivery",
        resource_id=row.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": row.provider, "event_type": row.event_type},
    )
    if execute_now:
        ws_settings = await get_or_create_workspace_settings(db, workspace_id)
        allow_hosts = list(ws_settings.allow_private_connector_hosts or [])
        await attempt_webhook_delivery(
            db,
            row,
            allow_private_hosts=allow_hosts,
            actor_id=actor_id,
            actor_email=actor_email,
        )
    await db.commit()
    await db.refresh(row)
    return row


async def list_webhook_deliveries(
    db: AsyncSession,
    *,
    workspace_id: str,
    status: str | None = None,
    provider: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    stmt = (
        select(WebhookOutboxDelivery)
        .where(WebhookOutboxDelivery.workspace_id == workspace_id)
        .order_by(WebhookOutboxDelivery.created_at.desc())
        .limit(max(1, min(200, limit)))
    )
    if status:
        stmt = stmt.where(WebhookOutboxDelivery.status == status)
    if provider:
        stmt = stmt.where(WebhookOutboxDelivery.provider == provider.lower())
    rows = (await db.execute(stmt)).scalars().all()
    return [serialize_delivery(row) for row in rows]
