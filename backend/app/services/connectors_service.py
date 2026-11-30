from datetime import timedelta
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import mask_secret
from app.core.ssrf import safe_request
from app.models.domain import CIConnection
from app.services.audit_service import append_audit_log
from app.services.settings_service import (
    HEALTH_TIMEOUT_SECONDS,
    SYNC_COOLDOWN_SECONDS,
    get_credential_cipher,
    get_or_create_workspace_settings,
    remaining_sync_cooldown,
    sanitize_connector_error,
    utcnow,
)


def _mask_connector_token(row: CIConnection) -> str:
    if not row.credentials_ciphertext:
        return ""
    try:
        plain = get_credential_cipher().decrypt(
            row.credentials_ciphertext,
            workspace_id=row.workspace_id,
            connector_id=row.id,
        )
        return mask_secret(plain)
    except Exception:
        return "****"


def serialize_connector(row: CIConnection) -> dict[str, Any]:
    return {
        "id": row.id,
        "provider": row.provider,
        "name": row.display_name,
        "base_url": row.base_url,
        "token_masked": _mask_connector_token(row),
        "health_status": row.last_health_status,
        "last_synced_at": row.last_sync_at.isoformat() if row.last_sync_at else None,
        "last_webhook_at": row.last_webhook_at.isoformat() if row.last_webhook_at else None,
        "last_error_sanitized": row.last_error_sanitized,
    }


async def list_connectors(db: AsyncSession, workspace_id: str) -> list[dict[str, Any]]:
    stmt = (
        select(CIConnection)
        .where(CIConnection.workspace_id == workspace_id)
        .order_by(CIConnection.created_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [serialize_connector(r) for r in rows]


async def get_connector_or_404(db: AsyncSession, workspace_id: str, connector_id: str) -> CIConnection:
    stmt = select(CIConnection).where(
        CIConnection.id == connector_id,
        CIConnection.workspace_id == workspace_id,
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Connector not found")
    return row


async def create_connector(
    db: AsyncSession,
    *,
    workspace_id: str,
    provider: str,
    name: str,
    base_url: str,
    api_token: str,
    actor_id: str | None,
    actor_email: str | None,
) -> dict[str, Any]:
    connector_id = str(uuid4())
    ciphertext = get_credential_cipher().encrypt(
        api_token or "",
        workspace_id=workspace_id,
        connector_id=connector_id,
    )
    now = utcnow()
    row = CIConnection(
        id=connector_id,
        workspace_id=workspace_id,
        provider=provider,
        display_name=name.strip(),
        base_url=base_url.strip(),
        credentials_ciphertext=ciphertext,
        last_health_status="unknown",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.created",
        resource_type="ci_connection",
        resource_id=connector_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": provider, "name": name.strip()},
    )
    await db.commit()
    await db.refresh(row)
    return serialize_connector(row)


async def delete_connector(
    db: AsyncSession,
    *,
    workspace_id: str,
    connector_id: str,
    actor_id: str | None,
    actor_email: str | None,
) -> dict[str, str]:
    row = await get_connector_or_404(db, workspace_id, connector_id)
    await db.delete(row)
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.deleted",
        resource_type="ci_connection",
        resource_id=connector_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": row.provider},
    )
    await db.commit()
    return {"status": "deleted", "connector_id": connector_id}


async def test_connector_health(
    db: AsyncSession,
    *,
    workspace_id: str,
    connector_id: str,
    actor_id: str | None,
    actor_email: str | None,
    timeout_seconds: float = HEALTH_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    row = await get_connector_or_404(db, workspace_id, connector_id)
    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    allowlist = list(ws_settings.allow_private_connector_hosts or [])

    try:
        resp = await safe_request(
            "GET",
            row.base_url,
            allow_private_hosts=allowlist,
            timeout=timeout_seconds,
        )
        if resp.status_code in {401, 403}:
            health_status, err_msg = "auth_error", f"Authentication failed (HTTP {resp.status_code})"
        elif 200 <= resp.status_code < 400:
            health_status, err_msg = "healthy", None
        else:
            health_status, err_msg = "degraded", f"Upstream returned HTTP {resp.status_code}"
    except Exception as exc:
        health_status, err_msg = sanitize_connector_error(exc)

    now = utcnow()
    row.last_health_status = health_status
    row.last_health_checked_at = now
    row.last_error_sanitized = err_msg
    row.updated_at = now

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.tested",
        resource_type="ci_connection",
        resource_id=connector_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"health_status": health_status},
    )
    await db.commit()
    return {
        "connector_id": row.id,
        "health_status": row.last_health_status,
        "last_error_sanitized": row.last_error_sanitized,
    }


async def request_connector_sync(
    db: AsyncSession,
    *,
    workspace_id: str,
    connector_id: str,
    actor_id: str | None,
    actor_email: str | None,
    cooldown_seconds: int = SYNC_COOLDOWN_SECONDS,
) -> dict[str, Any]:
    row = await get_connector_or_404(db, workspace_id, connector_id)
    now = utcnow()
    cutoff = now - timedelta(seconds=cooldown_seconds)

    # Atomic cooldown check-and-set in SQL to prevent concurrent sync race conditions
    stmt = (
        update(CIConnection)
        .where(
            CIConnection.id == connector_id,
            CIConnection.workspace_id == workspace_id,
            or_(
                CIConnection.last_sync_requested_at.is_(None),
                CIConnection.last_sync_requested_at <= cutoff,
            ),
        )
        .values(last_sync_requested_at=now, updated_at=now)
        .returning(CIConnection.id)
        # The row may already sit in the identity map with a naive timestamp (SQLite and other
        # drivers return naive datetimes), which makes the default "evaluate" sync raise TypeError
        # before the 429 below is produced. The SQL WHERE clause alone decides the claim.
        .execution_options(synchronize_session=False)
    )
    claimed = (await db.execute(stmt)).scalar_one_or_none()
    if claimed is None:
        await db.refresh(row)
        wait_sec = remaining_sync_cooldown(
            row.last_sync_requested_at,
            cooldown_seconds=cooldown_seconds,
            now=now,
        )
        raise HTTPException(
            status_code=429,
            detail=f"Sync cooldown active; retry in {wait_sec}s",
            headers={"Retry-After": str(wait_sec)},
        )

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.sync_requested",
        resource_type="ci_connection",
        resource_id=connector_id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"mode": "read_only_metadata_sync"},
    )
    await db.commit()
    return {
        "connector_id": row.id,
        "status": "queued",
        "mode": "read_only_metadata_sync",
        "cooldown_seconds": cooldown_seconds,
    }


async def mark_connector_synced(db: AsyncSession, workspace_id: str, connector_id: str) -> None:
    now = utcnow()
    stmt = (
        update(CIConnection)
        .where(CIConnection.id == connector_id, CIConnection.workspace_id == workspace_id)
        .values(last_sync_at=now, updated_at=now)
    )
    await db.execute(stmt)
    await db.commit()
