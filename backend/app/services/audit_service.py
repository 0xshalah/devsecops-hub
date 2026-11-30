from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import AuditLog


def _normalize_uuid_or_none(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(UUID(value))
    except ValueError:
        return None


def append_audit_log(
    db: AsyncSession,
    *,
    workspace_id: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_id: str | None = None,
    actor_type: str = "human",
    actor_email: str | None = None,
    reason: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an immutable audit log row inside the caller's active DB transaction."""
    entry = AuditLog(
        id=str(uuid4()),
        workspace_id=workspace_id,
        actor_id=_normalize_uuid_or_none(actor_id),
        actor_type=actor_type,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        reason=reason,
        metadata_json=metadata or {},
        created_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    return entry


def serialize_audit_log(entry: AuditLog) -> dict[str, Any]:
    meta = dict(entry.metadata_json or {})
    return {
        "id": entry.id,
        "workspace_id": entry.workspace_id,
        "actor_type": entry.actor_type,
        "actor_id": entry.actor_id,
        "actor_user_id": entry.actor_id,
        "actor_email": entry.actor_email,
        "action": entry.action,
        "resource_type": entry.resource_type,
        "target_type": entry.resource_type,
        "resource_id": entry.resource_id,
        "target_id": entry.resource_id,
        "reason": entry.reason,
        "metadata_json": meta,
        "old_status": meta.get("old_status"),
        "new_status": meta.get("new_status"),
        "expires_at": meta.get("expires_at"),
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
    }


async def list_audit_logs(
    db: AsyncSession,
    *,
    workspace_id: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    stmt = select(AuditLog).where(AuditLog.workspace_id == workspace_id)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    if resource_id:
        stmt = stmt.where(AuditLog.resource_id == resource_id)
    stmt = stmt.order_by(desc(AuditLog.created_at)).offset(offset).limit(min(limit, 500))
    rows = (await db.execute(stmt)).scalars().all()
    return [serialize_audit_log(r) for r in rows]


async def query_audit_logs(
    db: AsyncSession,
    *,
    workspace_id: str,
    action: str | None = None,
    actor_email: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    date_from: Any = None,
    date_to: Any = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    """Filterable, counted audit trail. `action` matches as a prefix so "connector." returns
    every connector event without listing them one by one."""
    conditions = [AuditLog.workspace_id == workspace_id]
    if action:
        conditions.append(AuditLog.action.like(f"{action}%"))
    if actor_email:
        conditions.append(AuditLog.actor_email.ilike(f"%{actor_email}%"))
    if resource_type:
        conditions.append(AuditLog.resource_type == resource_type)
    if resource_id:
        conditions.append(AuditLog.resource_id == resource_id)
    if date_from is not None:
        conditions.append(AuditLog.created_at >= date_from)
    if date_to is not None:
        conditions.append(AuditLog.created_at <= date_to)

    total = int(
        (await db.execute(select(func.count(AuditLog.id)).where(*conditions))).scalar() or 0
    )
    stmt = (
        select(AuditLog)
        .where(*conditions)
        .order_by(desc(AuditLog.created_at))
        .offset(max(offset, 0))
        .limit(min(limit, 500))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "items": [serialize_audit_log(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
