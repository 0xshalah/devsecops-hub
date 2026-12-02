"""Account-level deletion request with a seven day grace window."""

from datetime import timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.models.domain import AccountDeletionRequest
from app.services.audit_service import append_audit_log
from app.services.settings_service import utcnow

router = APIRouter(prefix="/api/v1/account", tags=["account"])

GRACE_DAYS = 7


class DeletionRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=500)


def _iso(value) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _serialize(row: AccountDeletionRequest | None) -> dict[str, Any]:
    if row is None or row.cancelled_at is not None or row.executed_at is not None:
        return {"status": "none", "execute_after": None, "requested_at": None}
    return {
        "status": "pending",
        "id": row.id,
        "reason": row.reason,
        "requested_at": _iso(row.requested_at),
        "execute_after": _iso(row.execute_after),
        "grace_days": GRACE_DAYS,
    }


@router.get("/deletion")
async def get_deletion_request(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(AccountDeletionRequest).where(
                AccountDeletionRequest.user_id == ctx.user.id
            )
        )
    ).scalar_one_or_none()
    return _serialize(row)


@router.post("/deletion")
async def request_deletion(
    payload: DeletionRequestPayload,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(AccountDeletionRequest).where(
                AccountDeletionRequest.user_id == ctx.user.id
            )
        )
    ).scalar_one_or_none()
    if row is not None and row.cancelled_at is None and row.executed_at is None:
        return _serialize(row)

    now = utcnow()
    if row is None:
        row = AccountDeletionRequest(
            user_id=ctx.user.id,
            email=ctx.user.email,
            reason=(payload.reason or "").strip()[:500] or None,
            requested_at=now,
            execute_after=now + timedelta(days=GRACE_DAYS),
        )
        db.add(row)
    else:
        row.reason = (payload.reason or "").strip()[:500] or None
        row.requested_at = now
        row.execute_after = now + timedelta(days=GRACE_DAYS)
        row.cancelled_at = None
        row.executed_at = None

    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="account.deletion_requested",
        resource_type="account",
        resource_id=ctx.user.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        reason=row.reason,
        metadata={"execute_after": _iso(row.execute_after), "grace_days": GRACE_DAYS},
    )
    await db.commit()
    return _serialize(row)


@router.delete("/deletion")
async def cancel_deletion(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(AccountDeletionRequest).where(
                AccountDeletionRequest.user_id == ctx.user.id,
                AccountDeletionRequest.cancelled_at.is_(None),
                AccountDeletionRequest.executed_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="No pending deletion request")
    row.cancelled_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="account.deletion_cancelled",
        resource_type="account",
        resource_id=ctx.user.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    await db.commit()
    return {"status": "cancelled"}
