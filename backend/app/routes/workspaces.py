import re
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext, WorkspaceRecord, auth_store, set_active_workspace_cookie
from app.core.database import get_db, is_postgres_configured
from app.core.rbac import Permission, require_permission
from app.models.domain import (
    PolicyGate,
    Workspace,
    WorkspaceMembership,
    WorkspaceSettings,
)
from app.services.audit_service import append_audit_log
from app.services.in_app_notification_service import emit_workspace_notification
from app.services.settings_service import utcnow

router = APIRouter(prefix="/api/v1", tags=["workspaces"])

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify_workspace(raw: str) -> str:
    slug = _SLUG_RE.sub("-", raw.strip().lower()).strip("-")[:48]
    return slug or f"ws-{uuid4().hex[:6]}"


def _normalize_uuid(val: str | None) -> str | None:
    if not val:
        return None
    try:
        return str(UUID(str(val)))
    except ValueError:
        return None


class WorkspaceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=80)
    slug: str | None = Field(default=None, min_length=2, max_length=64)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    mode: str = Field(default="team", min_length=1, max_length=16)
    switch_active: bool = True


class WorkspacePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=2, max_length=80)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)


@router.get("/workspaces")
async def list_user_workspaces(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    norm_uid = _normalize_uuid(ctx.user.id)
    if not norm_uid:
        return {"items": ctx.workspaces or []}
    rows = (
        await db.execute(
            select(Workspace, WorkspaceMembership.role)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
            .where(WorkspaceMembership.user_id == norm_uid)
            .order_by(WorkspaceMembership.created_at.asc())
        )
    ).all()
    workspace_ids = [ws.id for ws, _role in rows]
    role_counts: dict[str, dict[str, int]] = {}
    if workspace_ids:
        count_rows = (
            await db.execute(
                select(
                    WorkspaceMembership.workspace_id,
                    WorkspaceMembership.role,
                    func.count(WorkspaceMembership.id),
                )
                .where(WorkspaceMembership.workspace_id.in_(workspace_ids))
                .group_by(WorkspaceMembership.workspace_id, WorkspaceMembership.role)
            )
        ).all()
        for ws_id, role, count in count_rows:
            key = str(ws_id)
            role_counts.setdefault(key, {})[str(role)] = int(count)
    return {
        "items": [
            {
                "id": ws.id,
                "name": ws.name,
                "slug": ws.slug,
                "mode": ws.mode,
                "role": role,
                "created_at": ws.created_at.isoformat() if ws.created_at else None,
                "member_count": sum(role_counts.get(str(ws.id), {}).values()),
                "role_counts": role_counts.get(str(ws.id), {}),
            }
            for ws, role in rows
        ]
    }


@router.get("/workspaces/{workspace_id}/members")
async def list_workspace_members(
    workspace_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    """Member roster for one workspace the caller belongs to. Cross-tenant reads are 404."""
    norm_uid = _normalize_uuid(ctx.user.id)
    norm_ws_id = _normalize_uuid(workspace_id)
    if not norm_uid or not norm_ws_id:
        raise HTTPException(status_code=404, detail="Workspace not found")
    membership = (
        await db.execute(
            select(WorkspaceMembership.id).where(
                WorkspaceMembership.workspace_id == norm_ws_id,
                WorkspaceMembership.user_id == norm_uid,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(status_code=404, detail="Workspace not found")

    rows = (
        await db.execute(
            select(WorkspaceMembership)
            .where(WorkspaceMembership.workspace_id == norm_ws_id)
            .order_by(WorkspaceMembership.created_at.asc())
        )
    ).scalars().all()
    counts: dict[str, int] = {}
    for row in rows:
        counts[str(row.role)] = counts.get(str(row.role), 0) + 1
    return {
        "items": [
            {
                "id": row.id,
                "user_id": row.user_id,
                "workspace_id": row.workspace_id,
                "role": row.role,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
        "member_count": len(rows),
        "role_counts": counts,
    }


@router.post("/workspaces", status_code=201)
async def create_workspace(
    req: WorkspaceCreateRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    norm_uid = _normalize_uuid(ctx.user.id)
    if not norm_uid:
        raise HTTPException(status_code=400, detail="Valid user identity is required to create a workspace")

    clean_name = req.name.strip()
    base_slug = _slugify_workspace(req.slug or clean_name)
    candidate_slug = base_slug
    existing = (
        await db.execute(select(Workspace.id).where(Workspace.slug == candidate_slug))
    ).scalar_one_or_none()
    if existing is not None:
        candidate_slug = f"{base_slug[:40]}-{uuid4().hex[:6]}"

    now = utcnow()
    ws_id = str(uuid4())
    ws_mode = "personal" if req.mode == "personal" else "team"
    ws = Workspace(
        id=ws_id,
        name=clean_name,
        slug=candidate_slug,
        mode=ws_mode,
        created_by=norm_uid,
        created_at=now,
        updated_at=now,
    )
    try:
        async with db.begin_nested():
            db.add(ws)
            await db.flush()
    except IntegrityError:
        candidate_slug = f"{base_slug[:36]}-{uuid4().hex[:8]}"
        ws.slug = candidate_slug
        db.add(ws)
        await db.flush()

    db.add(
        WorkspaceMembership(
            id=str(uuid4()),
            workspace_id=ws.id,
            user_id=norm_uid,
            role="owner",
            created_at=now,
            updated_at=now,
        )
    )
    db.add(
        WorkspaceSettings(
            workspace_id=ws.id,
            mode=ws_mode,
            timezone=req.timezone.strip() or "UTC",
            updated_by=norm_uid,
            updated_at=now,
        )
    )
    db.add(
        PolicyGate(
            id=str(uuid4()),
            workspace_id=ws.id,
            name="Default Fail-Closed Release Gate",
            decision="pass",
            fail_closed=True,
            rules_json={"block_on_kev": True, "epss_block_threshold": 0.7},
            enabled=True,
            evaluated_at=now,
        )
    )
    append_audit_log(
        db,
        workspace_id=ws.id,
        action="workspace_created",
        resource_type="workspace",
        resource_id=ws.id,
        actor_id=norm_uid,
        actor_email=ctx.user.email,
        metadata={"name": ws.name, "slug": ws.slug, "mode": ws.mode},
    )
    await db.flush()

    await emit_workspace_notification(
        db,
        workspace_id=ws.id,
        event_type="workspace_created",
        severity="info",
        title=f"Welcome to {ws.name}",
        body="Your workspace is ready. Register your first service or connect a CI pipeline to start scanning.",
        action_url="/dashboard/overview",
        actor_user_id=norm_uid,
        metadata={"workspace_id": ws.id, "slug": ws.slug},
    )
    await db.commit()

    # Without Postgres the bearer path resolves workspaces from the in-memory auth store, so a
    # freshly created workspace has to exist there too or the caller immediately reads its own
    # workspace as 403. With Postgres configured the store is never consulted, so skip it.
    if not is_postgres_configured():
        normalized_id = str(UUID(ws.id))
        user_id = str(UUID(norm_uid))
        auth_store.workspaces[normalized_id] = WorkspaceRecord(
            id=normalized_id, name=ws.name, slug=ws.slug, mode=ws_mode
        )
        auth_store.add_membership(user_id, normalized_id, "owner")

    if req.switch_active:
        set_active_workspace_cookie(response, ws.id)

    return {
        "id": ws.id,
        "name": ws.name,
        "slug": ws.slug,
        "mode": ws.mode,
        "role": "owner",
        "timezone": req.timezone.strip() or "UTC",
        "created_at": ws.created_at.isoformat() if ws.created_at else None,
    }


@router.patch("/workspaces/{workspace_id}")
async def update_workspace(
    workspace_id: str,
    req: WorkspacePatchRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    norm_uid = _normalize_uuid(ctx.user.id)
    norm_ws_id = _normalize_uuid(workspace_id)
    if not norm_uid or not norm_ws_id:
        raise HTTPException(status_code=404, detail="Workspace not found")

    row = (
        await db.execute(
            select(Workspace, WorkspaceMembership.role)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
            .where(Workspace.id == norm_ws_id, WorkspaceMembership.user_id == norm_uid)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Workspace not found")

    ws, member_role = row
    if str(member_role).lower() != "owner":
        raise HTTPException(status_code=403, detail="Only workspace owners can update workspace settings")

    now = utcnow()
    changed: list[str] = []
    if req.name is not None:
        ws.name = req.name.strip()
        ws.updated_at = now
        changed.append("name")

    ws_settings = await db.get(WorkspaceSettings, ws.id)
    if req.timezone is not None and ws_settings is not None:
        ws_settings.timezone = req.timezone.strip()
        ws_settings.updated_by = norm_uid
        ws_settings.updated_at = now
        changed.append("timezone")

    append_audit_log(
        db,
        workspace_id=ws.id,
        action="workspace_updated",
        resource_type="workspace",
        resource_id=ws.id,
        actor_id=norm_uid,
        actor_email=ctx.user.email,
        metadata={"fields": changed},
    )
    await db.commit()
    return {
        "id": ws.id,
        "name": ws.name,
        "slug": ws.slug,
        "mode": ws.mode,
        "role": member_role,
        "timezone": ws_settings.timezone if ws_settings else "UTC",
    }
