"""SCIM 2.0 user/group provisioning and bearer token management routes."""

from __future__ import annotations

import hashlib
import secrets
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext, auth_store, utcnow
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.models.domain import SCIMGroup, SCIMToken, SCIMUser, WorkspaceMembership
from app.services.audit_service import append_audit_log
from app.services.scim_service import (
    ALLOWED_SCIM_ROLES,
    SCIM_LIST_SCHEMA,
    authenticate_scim_bearer,
    extract_scim_patch_fields,
    provision_scim_user,
    revoke_user_sessions,
    scim_group_json,
    scim_user_json,
)

router = APIRouter(prefix="/api/v1/scim", tags=["scim"])


class SCIMTokenCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=100)


class SCIMUserCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    externalId: str | None = Field(default=None, max_length=128)
    userName: str = Field(min_length=3, max_length=254)
    displayName: str | None = Field(default=None, max_length=120)
    active: bool = True
    role: str = Field(default="developer", max_length=32)


class SCIMUserPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")
    active: bool | None = None
    displayName: str | None = Field(default=None, max_length=120)
    role: str | None = Field(default=None, max_length=32)
    Operations: list[dict[str, Any]] | None = None


class SCIMGroupUpsert(BaseModel):
    model_config = ConfigDict(extra="ignore")
    externalId: str | None = Field(default=None, max_length=128)
    displayName: str = Field(min_length=1, max_length=120)
    mappedRole: str = Field(default="developer", max_length=32)
    members: list[dict[str, Any]] = Field(default_factory=list)


async def _require_scim_token(request: Request, db: AsyncSession = Depends(get_db)) -> SCIMToken:
    return await authenticate_scim_bearer(db, request.headers.get("authorization") or "")


@router.get("/tokens")
async def list_scim_tokens(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(SCIMToken).where(SCIMToken.workspace_id == ctx.workspace_id).order_by(desc(SCIMToken.created_at))
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": t.id,
                "name": t.name,
                "token_prefix": t.token_prefix,
                "revoked_at": t.revoked_at.isoformat() if t.revoked_at else None,
                "last_used_at": t.last_used_at.isoformat() if t.last_used_at else None,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in rows
        ]
    }


@router.post("/tokens", status_code=201)
async def create_scim_token(
    req: SCIMTokenCreate,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    raw_token = f"dsh_scim_{secrets.token_urlsafe(32)}"
    tok = SCIMToken(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        name=req.name.strip(),
        token_prefix=raw_token[:14],
        token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        created_by=ctx.user.id,
        created_at=utcnow(),
    )
    db.add(tok)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="scim.token_created",
        resource_type="scim_token",
        resource_id=tok.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"name": tok.name},
    )
    await db.commit()
    return {"id": tok.id, "name": tok.name, "token_prefix": tok.token_prefix, "token": raw_token}


@router.delete("/tokens/{token_id}")
async def revoke_scim_token(
    token_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, str]:
    tok = (
        await db.execute(select(SCIMToken).where(SCIMToken.id == token_id, SCIMToken.workspace_id == ctx.workspace_id))
    ).scalar_one_or_none()
    if tok is None:
        raise HTTPException(status_code=404, detail="SCIM token not found")
    tok.revoked_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="scim.token_revoked",
        resource_type="scim_token",
        resource_id=tok.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"name": tok.name},
    )
    await db.commit()
    return {"status": "revoked", "id": token_id}


@router.get("/v2/Users")
async def scim_list_users(db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)) -> dict[str, Any]:
    rows = (
        await db.execute(select(SCIMUser).where(SCIMUser.workspace_id == tok.workspace_id).order_by(SCIMUser.created_at.asc()))
    ).scalars().all()
    await db.commit()
    return {"schemas": [SCIM_LIST_SCHEMA], "totalResults": len(rows), "Resources": [scim_user_json(r) for r in rows]}


@router.post("/v2/Users", status_code=201)
async def scim_create_user(
    req: SCIMUserCreate, db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)
) -> dict[str, Any]:
    row = await provision_scim_user(
        db,
        tok=tok,
        user_name=req.userName,
        display_name=req.displayName,
        external_id=req.externalId,
        active=req.active,
        raw_role=req.role,
    )
    return scim_user_json(row)


@router.get("/v2/Users/{scim_user_id}")
async def scim_get_user(
    scim_user_id: str, db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)
) -> dict[str, Any]:
    row = (
        await db.execute(select(SCIMUser).where(SCIMUser.id == scim_user_id, SCIMUser.workspace_id == tok.workspace_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM user not found")
    return scim_user_json(row)


@router.patch("/v2/Users/{scim_user_id}")
async def scim_patch_user(
    scim_user_id: str, req: SCIMUserPatch, db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)
) -> dict[str, Any]:
    row = (
        await db.execute(select(SCIMUser).where(SCIMUser.id == scim_user_id, SCIMUser.workspace_id == tok.workspace_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM user not found")
    new_active, new_display, new_role = extract_scim_patch_fields(
        active=req.active, display_name=req.displayName, role=req.role, operations=req.Operations
    )
    revoked_sessions = 0
    if new_display is not None:
        row.display_name = new_display.strip()
    if new_role is not None and new_role.strip().lower() in ALLOWED_SCIM_ROLES:
        row.role = new_role.strip().lower()
    if new_active is not None:
        row.active = bool(new_active)
        if not row.active:
            revoked_sessions = revoke_user_sessions(row.user_id)
            auth_store.memberships.pop((row.user_id, tok.workspace_id), None)
        elif row.user_id in auth_store.users:
            auth_store.users[row.user_id].is_active = True
    row.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=tok.workspace_id,
        action="scim.user_deprovisioned" if new_active is False else "scim.user_updated",
        resource_type="scim_user",
        resource_id=row.id,
        actor_type="system",
        actor_email=f"scim:{tok.name}",
        metadata={"active": row.active, "role": row.role, "revoked_sessions": revoked_sessions},
    )
    await db.commit()
    await db.refresh(row)
    return scim_user_json(row)


@router.delete("/v2/Users/{scim_user_id}", status_code=204)
async def scim_delete_user(
    scim_user_id: str, db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)
) -> Response:
    row = (
        await db.execute(select(SCIMUser).where(SCIMUser.id == scim_user_id, SCIMUser.workspace_id == tok.workspace_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM user not found")
    revoked_sessions = revoke_user_sessions(row.user_id)
    auth_store.memberships.pop((row.user_id, tok.workspace_id), None)
    mem = (
        await db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == tok.workspace_id, WorkspaceMembership.user_id == row.user_id
            )
        )
    ).scalar_one_or_none()
    if mem is not None:
        await db.delete(mem)
    await db.delete(row)
    append_audit_log(
        db,
        workspace_id=tok.workspace_id,
        action="scim.user_deleted",
        resource_type="scim_user",
        resource_id=scim_user_id,
        actor_type="system",
        actor_email=f"scim:{tok.name}",
        metadata={"user_name": row.user_name, "revoked_sessions": revoked_sessions},
    )
    await db.commit()
    return Response(status_code=204)


@router.get("/v2/Groups")
async def scim_list_groups(db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)) -> dict[str, Any]:
    rows = (
        await db.execute(select(SCIMGroup).where(SCIMGroup.workspace_id == tok.workspace_id).order_by(SCIMGroup.created_at.asc()))
    ).scalars().all()
    return {"schemas": [SCIM_LIST_SCHEMA], "totalResults": len(rows), "Resources": [scim_group_json(r) for r in rows]}


@router.post("/v2/Groups", status_code=201)
async def scim_create_group(
    req: SCIMGroupUpsert, db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)
) -> dict[str, Any]:
    role = req.mappedRole.strip().lower() if req.mappedRole.strip().lower() in ALLOWED_SCIM_ROLES else "developer"
    member_ids = [str(m["value"]) for m in req.members if isinstance(m, dict) and m.get("value")]
    now = utcnow()
    row = SCIMGroup(
        id=str(uuid4()),
        workspace_id=tok.workspace_id,
        external_id=req.externalId,
        display_name=req.displayName.strip(),
        mapped_role=role,
        member_ids_json=member_ids,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=tok.workspace_id,
        action="scim.group_created",
        resource_type="scim_group",
        resource_id=row.id,
        actor_type="system",
        actor_email=f"scim:{tok.name}",
        metadata={"display_name": row.display_name, "mapped_role": role, "members": len(member_ids)},
    )
    await db.commit()
    await db.refresh(row)
    return scim_group_json(row)


@router.get("/v2/Groups/{group_id}")
async def scim_get_group(
    group_id: str, db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)
) -> dict[str, Any]:
    row = (
        await db.execute(select(SCIMGroup).where(SCIMGroup.id == group_id, SCIMGroup.workspace_id == tok.workspace_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM group not found")
    return scim_group_json(row)


@router.patch("/v2/Groups/{group_id}")
async def scim_patch_group(
    group_id: str, req: SCIMGroupUpsert, db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)
) -> dict[str, Any]:
    row = (
        await db.execute(select(SCIMGroup).where(SCIMGroup.id == group_id, SCIMGroup.workspace_id == tok.workspace_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM group not found")
    row.display_name = req.displayName.strip()
    if req.mappedRole.strip().lower() in ALLOWED_SCIM_ROLES:
        row.mapped_role = req.mappedRole.strip().lower()
    row.member_ids_json = [str(m["value"]) for m in req.members if isinstance(m, dict) and m.get("value")]
    row.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=tok.workspace_id,
        action="scim.group_updated",
        resource_type="scim_group",
        resource_id=row.id,
        actor_type="system",
        actor_email=f"scim:{tok.name}",
        metadata={"display_name": row.display_name, "members": len(row.member_ids_json)},
    )
    await db.commit()
    await db.refresh(row)
    return scim_group_json(row)


@router.delete("/v2/Groups/{group_id}", status_code=204)
async def scim_delete_group(
    group_id: str, db: AsyncSession = Depends(get_db), tok: SCIMToken = Depends(_require_scim_token)
) -> Response:
    row = (
        await db.execute(select(SCIMGroup).where(SCIMGroup.id == group_id, SCIMGroup.workspace_id == tok.workspace_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="SCIM group not found")
    await db.delete(row)
    append_audit_log(
        db,
        workspace_id=tok.workspace_id,
        action="scim.group_deleted",
        resource_type="scim_group",
        resource_id=group_id,
        actor_type="system",
        actor_email=f"scim:{tok.name}",
        metadata={"display_name": row.display_name},
    )
    await db.commit()
    return Response(status_code=204)
