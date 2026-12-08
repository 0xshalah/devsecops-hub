"""Service account tokens (scope/expiry/rotation) and dual-control break-glass owner elevation."""

from __future__ import annotations

from datetime import timedelta, timezone
import hashlib
import secrets
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext, auth_store, utcnow
from app.core.database import get_db
from app.core.rbac import Permission, require_permission, validate_custom_role_permissions
from app.models.domain import ApprovalRequest, BreakGlassGrant, ServiceAccount, WorkspaceMembership
from app.services.audit_service import append_audit_log

router = APIRouter(prefix="/api/v1", tags=["service-accounts"])

BREAK_GLASS_ACTION = "break_glass.owner_elevation"


class ServiceAccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    scopes: list[str] = Field(min_length=1, max_length=40)
    expires_in_days: int = Field(default=30, ge=1, le=365)


class ServiceAccountRotate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expires_in_days: int = Field(default=30, ge=1, le=365)


class BreakGlassRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=5, max_length=500)
    duration_minutes: int = Field(default=30, ge=5, le=120)


class BreakGlassActivatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approval_id: str = Field(min_length=8, max_length=64)


def _serialize_sa(row: ServiceAccount) -> dict[str, Any]:
    now = utcnow()
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    status = "revoked" if row.revoked_at is not None else ("expired" if exp <= now else "active")
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "name": row.name,
        "description": row.description,
        "scopes": sorted(str(s) for s in (row.scopes_json or [])),
        "token_prefix": row.token_prefix,
        "status": status,
        "expires_at": exp.isoformat(),
        "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
        "rotated_at": row.rotated_at.isoformat() if row.rotated_at else None,
        "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _serialize_grant(row: BreakGlassGrant) -> dict[str, Any]:
    now = utcnow()
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    status = "revoked" if row.revoked_at is not None else ("expired" if exp <= now else "active")
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "target_user_id": row.target_user_id,
        "target_user_email": row.target_user_email,
        "approval_id": row.approval_id,
        "previous_role": row.previous_role,
        "reason": row.reason,
        "role": "owner",
        "status": status,
        "expires_at": exp.isoformat(),
        "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/service-accounts")
async def list_service_accounts(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(ServiceAccount)
            .where(ServiceAccount.workspace_id == ctx.workspace_id)
            .order_by(desc(ServiceAccount.created_at))
        )
    ).scalars().all()
    return {"items": [_serialize_sa(r) for r in rows]}


@router.post("/service-accounts", status_code=201)
async def create_service_account(
    req: ServiceAccountCreate,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    valid, unknown, forbidden = validate_custom_role_permissions(req.scopes)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown scopes: {', '.join(unknown)}")
    if forbidden:
        raise HTTPException(status_code=403, detail=f"Owner-only scopes forbidden on service accounts: {', '.join(forbidden)}")

    raw_token = f"dsh_sa_{secrets.token_urlsafe(32)}"
    now = utcnow()
    row = ServiceAccount(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        name=req.name.strip(),
        description=(req.description or "").strip() or None,
        scopes_json=valid,
        token_prefix=raw_token[:12],
        token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        expires_at=now + timedelta(days=req.expires_in_days),
        created_by=ctx.user.id,
        created_at=now,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="service_account.created",
        resource_type="service_account",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"name": row.name, "scopes": valid, "expires_at": row.expires_at.isoformat()},
    )
    await db.commit()
    await db.refresh(row)
    payload = _serialize_sa(row)
    payload["token"] = raw_token
    return payload


@router.post("/service-accounts/{sa_id}/rotate")
async def rotate_service_account(
    sa_id: str,
    req: ServiceAccountRotate,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(ServiceAccount).where(ServiceAccount.id == sa_id, ServiceAccount.workspace_id == ctx.workspace_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Service account not found")
    if row.revoked_at is not None:
        raise HTTPException(status_code=409, detail="Cannot rotate a revoked service account")
    raw_token = f"dsh_sa_{secrets.token_urlsafe(32)}"
    now = utcnow()
    row.token_prefix = raw_token[:12]
    row.token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    row.expires_at = now + timedelta(days=req.expires_in_days)
    row.rotated_at = now
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="service_account.rotated",
        resource_type="service_account",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"name": row.name, "expires_at": row.expires_at.isoformat()},
    )
    await db.commit()
    await db.refresh(row)
    payload = _serialize_sa(row)
    payload["token"] = raw_token
    return payload


@router.delete("/service-accounts/{sa_id}")
async def revoke_service_account(
    sa_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, str]:
    row = (
        await db.execute(
            select(ServiceAccount).where(ServiceAccount.id == sa_id, ServiceAccount.workspace_id == ctx.workspace_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Service account not found")
    row.revoked_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="service_account.revoked",
        resource_type="service_account",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"name": row.name},
    )
    await db.commit()
    return {"status": "revoked", "id": sa_id}


@router.get("/break-glass")
async def list_break_glass_grants(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUDIT_READ)),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(BreakGlassGrant)
            .where(BreakGlassGrant.workspace_id == ctx.workspace_id)
            .order_by(desc(BreakGlassGrant.created_at))
        )
    ).scalars().all()
    return {"items": [_serialize_grant(r) for r in rows]}


@router.post("/break-glass/request", status_code=201)
async def request_break_glass(
    req: BreakGlassRequestPayload,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.FINDINGS_READ)),
) -> dict[str, Any]:
    approval = ApprovalRequest(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        action=BREAK_GLASS_ACTION,
        resource_type="workspace_membership",
        resource_id=ctx.user.id,
        reason=req.reason.strip(),
        payload_json={"duration_minutes": req.duration_minutes, "previous_role": ctx.role},
        status="pending",
        requested_by=ctx.user.id,
        requested_by_email=ctx.user.email,
    )
    db.add(approval)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="break_glass.requested",
        resource_type="approval_request",
        resource_id=approval.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"duration_minutes": req.duration_minutes, "reason": req.reason.strip()},
    )
    await db.commit()
    return {"approval_id": approval.id, "status": "pending", "duration_minutes": req.duration_minutes}


@router.post("/break-glass/activate")
async def activate_break_glass(
    req: BreakGlassActivatePayload,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    approval = (
        await db.execute(
            select(ApprovalRequest).where(
                ApprovalRequest.id == req.approval_id,
                ApprovalRequest.workspace_id == ctx.workspace_id,
                ApprovalRequest.action == BREAK_GLASS_ACTION,
            )
        )
    ).scalar_one_or_none()
    if approval is None or approval.status != "approved" or approval.requested_by != ctx.user.id:
        raise HTTPException(status_code=409, detail="An approved dual-control break-glass request is required")

    payload = approval.payload_json or {}
    ttl_min = max(5, min(120, int(payload.get("duration_minutes") or 30)))
    previous_role = str(payload.get("previous_role") or ctx.role)
    now = utcnow()
    approval.status = "used"

    # Elevate membership role to owner in DB (if present) and in-memory store
    mem_row = (
        await db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == ctx.workspace_id,
                WorkspaceMembership.user_id == ctx.user.id,
            )
        )
    ).scalar_one_or_none()
    if mem_row is not None:
        mem_row.role = "owner"
        mem_row.updated_at = now
    if (ctx.user.id, ctx.workspace_id) in auth_store.memberships:
        auth_store.memberships[(ctx.user.id, ctx.workspace_id)].role = "owner"

    grant = BreakGlassGrant(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        target_user_id=ctx.user.id,
        target_user_email=ctx.user.email,
        approval_id=approval.id,
        previous_role=previous_role,
        reason=approval.reason or "emergency break-glass",
        granted_by=approval.decided_by,
        expires_at=now + timedelta(minutes=ttl_min),
        created_at=now,
    )
    db.add(grant)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="break_glass.activated",
        resource_type="break_glass_grant",
        resource_id=grant.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"approval_id": approval.id, "previous_role": previous_role, "expires_at": grant.expires_at.isoformat()},
    )
    await db.commit()
    await db.refresh(grant)
    return _serialize_grant(grant)


@router.post("/break-glass/{grant_id}/revoke")
async def revoke_break_glass(
    grant_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    grant = (
        await db.execute(
            select(BreakGlassGrant).where(BreakGlassGrant.id == grant_id, BreakGlassGrant.workspace_id == ctx.workspace_id)
        )
    ).scalar_one_or_none()
    if grant is None:
        raise HTTPException(status_code=404, detail="Break-glass grant not found")
    now = utcnow()
    grant.revoked_at = now
    mem_row = (
        await db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == ctx.workspace_id,
                WorkspaceMembership.user_id == grant.target_user_id,
            )
        )
    ).scalar_one_or_none()
    if mem_row is not None:
        mem_row.role = grant.previous_role
        mem_row.updated_at = now
    if (grant.target_user_id, ctx.workspace_id) in auth_store.memberships:
        auth_store.memberships[(grant.target_user_id, ctx.workspace_id)].role = grant.previous_role
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="break_glass.revoked",
        resource_type="break_glass_grant",
        resource_id=grant.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"target_user_id": grant.target_user_id, "restored_role": grant.previous_role},
    )
    await db.commit()
    return {"status": "revoked", "id": grant.id, "restored_role": grant.previous_role}
