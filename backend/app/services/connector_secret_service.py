"""Connector webhook secret rotation with bounded grace period and audit logging (N3)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import CIConnection
from app.services.audit_service import append_audit_log
from app.services.connectors_service import get_connector_or_404
from app.services.settings_service import get_credential_cipher, utcnow


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def is_grace_active(conn: CIConnection, *, now: datetime | None = None) -> bool:
    expires_at = _as_utc(conn.webhook_secret_grace_expires_at)
    if not conn.previous_webhook_secret_ciphertext or expires_at is None:
        return False
    return (now or utcnow()) < expires_at


def resolve_valid_webhook_secrets(
    conn: CIConnection | None,
    *,
    fallback_secret: str,
) -> list[str]:
    """Return active plaintext webhook secrets (current + previous while in grace window)."""
    if conn is None or not conn.webhook_secret_ciphertext:
        cleaned = fallback_secret.strip()
        return [cleaned] if cleaned else []

    cipher = get_credential_cipher()
    candidates: list[str] = []
    try:
        current = cipher.decrypt(
            conn.webhook_secret_ciphertext,
            workspace_id=conn.workspace_id,
            connector_id=conn.id,
        )
        if current:
            candidates.append(current)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Webhook secret verification unavailable") from exc

    if is_grace_active(conn):
        try:
            previous = cipher.decrypt(
                conn.previous_webhook_secret_ciphertext or "",
                workspace_id=conn.workspace_id,
                connector_id=conn.id,
            )
            if previous and previous not in candidates:
                candidates.append(previous)
        except Exception:
            pass
    return candidates


async def rotate_connector_webhook_secret(
    db: AsyncSession,
    *,
    workspace_id: str,
    connector_id: str,
    new_secret: str | None,
    grace_minutes: int,
    actor_id: str | None,
    actor_email: str,
) -> dict[str, Any]:
    row = await get_connector_or_404(db, workspace_id, connector_id)
    now = utcnow()
    bounded_grace = max(0, min(1440, int(grace_minutes)))
    generated = not (new_secret and new_secret.strip())
    plaintext = new_secret.strip() if new_secret and new_secret.strip() else secrets.token_urlsafe(32)
    if len(plaintext) < 16:
        raise HTTPException(status_code=422, detail="Webhook secret must be at least 16 characters")

    had_previous = bool(row.webhook_secret_ciphertext)
    if had_previous and bounded_grace > 0:
        row.previous_webhook_secret_ciphertext = row.webhook_secret_ciphertext
        row.webhook_secret_grace_expires_at = now + timedelta(minutes=bounded_grace)
    else:
        row.previous_webhook_secret_ciphertext = None
        row.webhook_secret_grace_expires_at = None

    row.webhook_secret_ciphertext = get_credential_cipher().encrypt(
        plaintext,
        workspace_id=workspace_id,
        connector_id=row.id,
    )
    row.updated_at = now
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.secret_rotated",
        resource_type="ci_connection",
        resource_id=row.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={
            "provider": row.provider,
            "grace_minutes": bounded_grace if had_previous else 0,
            "grace_active": is_grace_active(row, now=now),
            "generated": generated,
        },
    )
    await db.commit()
    await db.refresh(row)
    result: dict[str, Any] = {
        "connector_id": row.id,
        "provider": row.provider,
        "grace_active": is_grace_active(row, now=now),
        "webhook_secret_grace_expires_at": (
            row.webhook_secret_grace_expires_at.isoformat() if row.webhook_secret_grace_expires_at else None
        ),
        "rotated_at": now.isoformat(),
    }
    if generated:
        result["generated_secret"] = plaintext
    return result


async def revoke_previous_webhook_secret(
    db: AsyncSession,
    *,
    workspace_id: str,
    connector_id: str,
    actor_id: str | None,
    actor_email: str,
) -> dict[str, Any]:
    row = await get_connector_or_404(db, workspace_id, connector_id)
    now = utcnow()
    had_grace = bool(row.previous_webhook_secret_ciphertext)
    row.previous_webhook_secret_ciphertext = None
    row.webhook_secret_grace_expires_at = None
    row.updated_at = now
    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="connector.previous_secret_revoked",
        resource_type="ci_connection",
        resource_id=row.id,
        actor_id=actor_id,
        actor_email=actor_email,
        metadata={"provider": row.provider, "had_previous_secret": had_grace},
    )
    await db.commit()
    await db.refresh(row)
    return {
        "connector_id": row.id,
        "provider": row.provider,
        "grace_active": False,
        "webhook_secret_grace_expires_at": None,
        "revoked_at": now.isoformat(),
    }
