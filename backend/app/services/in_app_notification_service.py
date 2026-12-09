from datetime import datetime, timezone
import logging
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
import httpx
from sqlalchemy import and_, delete, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.pii_redaction import redact_pii
from app.models.domain import WorkspaceMembership
from app.models.notification import InAppNotification
from app.services.audit_service import append_audit_log
from app.services.realtime_service import emit_realtime_event

logger = logging.getLogger(__name__)

VALID_EVENT_TYPES = frozenset(
    {
        "policy_gate_failed",
        "kev_detected",
        "sla_breach",
        "scan_completed",
        "member_invited",
        "role_changed",
        "evidence_exported",
        "automation_digest",
        "approval_requested",
        "approval_decided",
        "workspace_created",
    }
)


def _normalize_uuid(val: str | None) -> str | None:
    if not val:
        return None
    try:
        return str(UUID(str(val)))
    except ValueError:
        return None


def _sanitize_action_url(url: str | None) -> str | None:
    if not url:
        return None
    cleaned = url.strip()
    if not cleaned.startswith("/") or cleaned.startswith("//") or "\\" in cleaned:
        return None
    return cleaned[:256]


def serialize_in_app_notification(row: InAppNotification) -> dict[str, Any]:
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "recipient_user_id": row.recipient_user_id,
        "event_type": row.event_type,
        "severity": row.severity,
        "title": row.title,
        "body": row.body,
        "action_url": row.action_url,
        "metadata_json": dict(row.metadata_json or {}),
        "read_at": row.read_at.isoformat() if row.read_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


async def _broadcast_realtime_ping(workspace_id: str, payload: dict[str, Any]) -> None:
    """Best-effort lightweight ping to InsForge Realtime (ID + metadata only, never sensitive content)."""
    base = (settings.insforge_url or "").strip().rstrip("/")
    service_key = (settings.insforge_service_key or "").strip()
    if not base or not service_key:
        return
    try:
        async with httpx.AsyncClient(timeout=1.5, follow_redirects=False) as client:
            await client.post(
                f"{base}/api/realtime/publish",
                headers={
                    "Authorization": f"Bearer {service_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "channel": f"workspace:{workspace_id}:notifications",
                    "event": "notification_created",
                    "payload": payload,
                },
            )
    except Exception as exc:
        logger.debug("Realtime notification ping skipped: %s", type(exc).__name__)


async def emit_workspace_notification(
    db: AsyncSession,
    *,
    workspace_id: str,
    event_type: str,
    severity: str,
    title: str,
    body: str,
    action_url: str | None = None,
    actor_user_id: str | None = None,
    target_roles: tuple[str, ...] | list[str] | None = None,
    metadata: dict[str, Any] | None = None,
    commit: bool = False,
) -> int:
    """Fan-out in-app notifications to active workspace members using a savepoint.

    Best-effort: never aborts or fails the caller's primary database transaction.
    """
    if event_type not in VALID_EVENT_TYPES:
        logger.warning("Unknown in-app notification event_type=%s", event_type)
        return 0

    now = datetime.now(timezone.utc)
    safe_url = _sanitize_action_url(action_url)
    safe_title = redact_pii(title.strip())[:160]
    safe_body = redact_pii(body.strip())[:500]
    safe_meta = metadata if isinstance(metadata, dict) else {}
    created_ids: list[str] = []

    try:
        async with db.begin_nested():
            mem_stmt = select(WorkspaceMembership.user_id).where(
                WorkspaceMembership.workspace_id == workspace_id
            )
            if target_roles:
                mem_stmt = mem_stmt.where(WorkspaceMembership.role.in_(list(target_roles)))
            member_ids = [str(uid) for uid in (await db.execute(mem_stmt)).scalars().all()]

            norm_actor = _normalize_uuid(actor_user_id)
            recipients: list[str | None] = list(dict.fromkeys(member_ids))
            if not recipients and norm_actor:
                recipients = [norm_actor]
            if not recipients:
                recipients = [None]

            for uid in recipients:
                nid = str(uuid4())
                created_ids.append(nid)
                db.add(
                    InAppNotification(
                        id=nid,
                        workspace_id=workspace_id,
                        recipient_user_id=uid,
                        event_type=event_type,
                        severity=severity,
                        title=safe_title,
                        body=safe_body,
                        action_url=safe_url,
                        metadata_json=safe_meta,
                        created_at=now,
                    )
                )
            await db.flush()
            if created_ids:
                await emit_realtime_event(
                    db,
                    workspace_id=workspace_id,
                    event_type="notification.created",
                    resource_type="notification",
                    resource_id=created_ids[0],
                    payload={
                        "id": created_ids[0],
                        "event_type": event_type,
                        "severity": severity,
                        "title": safe_title,
                        "body": safe_body,
                        "action_url": safe_url,
                        "recipient_count": len(created_ids),
                        "created_at": now.isoformat(),
                    },
                )
        if commit:
            await db.commit()
    except Exception as exc:
        logger.warning("emit_workspace_notification failed (%s)", type(exc).__name__)
        return 0

    if created_ids:
        await _broadcast_realtime_ping(
            workspace_id,
            {
                "id": created_ids[0],
                "workspace_id": workspace_id,
                "event_type": event_type,
                "severity": severity,
                "title": safe_title,
                "action_url": safe_url,
                "created_at": now.isoformat(),
            },
        )
    return len(created_ids)


def _recipient_filter(workspace_id: str, user_id: str):
    norm_uid = _normalize_uuid(user_id)
    if norm_uid:
        return and_(
            InAppNotification.workspace_id == workspace_id,
            or_(
                InAppNotification.recipient_user_id == norm_uid,
                InAppNotification.recipient_user_id.is_(None),
            ),
        )
    return and_(
        InAppNotification.workspace_id == workspace_id,
        InAppNotification.recipient_user_id.is_(None),
    )


async def list_user_notifications(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    unread_only: bool = False,
    event_type: str | None = None,
    limit: int = 30,
) -> dict[str, Any]:
    base_filter = _recipient_filter(workspace_id, user_id)
    type_filter = [InAppNotification.event_type == event_type] if event_type else []
    items_stmt = select(InAppNotification).where(base_filter, *type_filter)
    if unread_only:
        items_stmt = items_stmt.where(InAppNotification.read_at.is_(None))
    items_stmt = items_stmt.order_by(desc(InAppNotification.created_at)).limit(max(1, min(limit, 50)))
    rows = (await db.execute(items_stmt)).scalars().all()

    # Bounded unread count (cap at 100 for fast partial index scan; UI renders 99+).
    # It follows the active event-type filter so the badge matches the list on screen.
    unread_subq = (
        select(InAppNotification.id)
        .where(base_filter, *type_filter, InAppNotification.read_at.is_(None))
        .limit(100)
        .subquery()
    )
    unread_count = int((await db.execute(select(func.count()).select_from(unread_subq))).scalar() or 0)

    return {
        "items": [serialize_in_app_notification(r) for r in rows],
        "unread_count": unread_count,
    }


async def mark_notification_read(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    notification_id: str,
) -> dict[str, Any]:
    base_filter = _recipient_filter(workspace_id, user_id)
    row = (
        await db.execute(
            select(InAppNotification).where(base_filter, InAppNotification.id == notification_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found")

    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(row)
    return serialize_in_app_notification(row)


async def mark_all_notifications_read(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    up_to: datetime | None = None,
) -> dict[str, Any]:
    base_filter = _recipient_filter(workspace_id, user_id)
    now = datetime.now(timezone.utc)
    conds = [base_filter, InAppNotification.read_at.is_(None)]
    if up_to is not None:
        watermark = up_to if up_to.tzinfo else up_to.replace(tzinfo=timezone.utc)
        conds.append(InAppNotification.created_at <= watermark)

    result = await db.execute(
        update(InAppNotification).where(*conds).values(read_at=now)
    )
    await db.commit()
    return {"status": "ok", "marked_count": int(result.rowcount or 0)}


async def delete_user_notification(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    notification_id: str,
) -> dict[str, str]:
    base_filter = _recipient_filter(workspace_id, user_id)
    result = await db.execute(
        delete(InAppNotification).where(base_filter, InAppNotification.id == notification_id)
    )
    if not result.rowcount:
        raise HTTPException(status_code=404, detail="Notification not found")
    await db.commit()
    return {"status": "deleted", "id": notification_id}


async def bulk_delete_user_notifications(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    ids: list[str] | None = None,
    read_only: bool = False,
    actor_email: str | None = None,
) -> dict[str, Any]:
    base_filter = _recipient_filter(workspace_id, user_id)
    conditions = [base_filter]
    if ids:
        conditions.append(InAppNotification.id.in_(ids))
    if read_only:
        conditions.append(InAppNotification.read_at.is_not(None))
    result = await db.execute(delete(InAppNotification).where(*conditions))
    count = int(result.rowcount or 0)
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="notification.cleared",
        resource_type="in_app_notification",
        resource_id=None,
        actor_id=user_id,
        actor_email=actor_email,
        metadata={"count": count, "read_only": read_only, "explicit_ids": bool(ids)},
    )
    await db.commit()
    return {"status": "deleted", "count": count}
