import csv
import io
import re
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext, auth_store
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.models.domain import CustomRole, PolicyGate, ScanRun, WorkspaceMembership
from app.services.storage_service import StorageError, get_storage_adapter
from app.services.audit_service import append_audit_log, list_audit_logs as list_audit_logs_db, query_audit_logs
from app.services.in_app_notification_service import emit_workspace_notification
from app.services.ingest_service import list_scan_runs as list_scan_runs_db, trigger_scan_run as trigger_scan_run_db
from app.services.mfa_service import require_step_up_if_mfa_enabled
from app.services.records_service import archive_records
from app.services.settings_service import utcnow

router = APIRouter(prefix="/api/v1", tags=["governance"])


_BUILTIN_ROLES = frozenset({"owner", "appsec", "developer", "auditor"})


class MemberAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str | None = Field(default=None, min_length=1, max_length=64)
    email: str | None = Field(default=None, min_length=3, max_length=254)
    role: str = Field(min_length=2, max_length=64)


class MemberRolePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(min_length=2, max_length=64)


async def _validate_workspace_role(db: AsyncSession, workspace_id: str, raw_role: str) -> str:
    role = raw_role.strip().lower()
    if role in _BUILTIN_ROLES:
        return role
    if role.startswith("custom:"):
        slug = role[len("custom:") :]
        exists = (
            await db.execute(
                select(CustomRole.id).where(
                    CustomRole.workspace_id == workspace_id,
                    CustomRole.slug == slug,
                )
            )
        ).scalar_one_or_none()
        if exists is not None:
            return role
        raise HTTPException(status_code=404, detail="Custom role not found in workspace")
    raise HTTPException(status_code=422, detail="Invalid workspace role")


class ScanTriggerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_id: str = Field(min_length=1, max_length=64)
    branch: str = Field(default="main", min_length=1, max_length=128)


class PolicyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    fail_closed: bool = True
    rules_json: dict[str, Any] = Field(default_factory=dict)


class PolicyPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=120)
    fail_closed: bool | None = None
    rules_json: dict[str, Any] | None = None
    enabled: bool | None = None


async def _owner_count(db: AsyncSession, workspace_id: str) -> int:
    stmt = select(func.count(WorkspaceMembership.id)).where(
        WorkspaceMembership.workspace_id == workspace_id,
        WorkspaceMembership.role == "owner",
    )
    return int((await db.execute(stmt)).scalar() or 0)


@router.get("/members")
async def list_members(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.MEMBERS_READ)),
) -> dict[str, Any]:
    stmt = (
        select(WorkspaceMembership)
        .where(WorkspaceMembership.workspace_id == ctx.workspace_id)
        .order_by(WorkspaceMembership.created_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "id": m.id,
                "user_id": m.user_id,
                "email": (
                    auth_store.users[str(m.user_id)].email
                    if str(m.user_id) in auth_store.users
                    else None
                ),
                "workspace_id": m.workspace_id,
                "role": m.role,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in rows
        ]
    }


@router.post("/members", status_code=201)
async def add_member(
    req: MemberAddRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.MEMBERS_WRITE)),
) -> dict[str, Any]:
    try:
        raw_user_id = req.user_id
        if not raw_user_id and req.email:
            raw_user_id = auth_store.users_by_email.get(req.email.strip().lower())
        if not raw_user_id:
            raise HTTPException(status_code=404, detail="No user found for that email")
        norm_uid = str(UUID(raw_user_id))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="user_id must be a valid InsForge user UUID") from exc

    existing = (
        await db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == ctx.workspace_id,
                WorkspaceMembership.user_id == norm_uid,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="User is already a member of this workspace")

    role_name = await _validate_workspace_role(db, ctx.workspace_id, req.role)
    now = utcnow()
    mem = WorkspaceMembership(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        user_id=norm_uid,
        role=role_name,
        created_at=now,
        updated_at=now,
    )
    db.add(mem)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="member.added",
        resource_type="workspace_membership",
        resource_id=mem.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"target_user_id": norm_uid, "role": role_name},
    )
    await db.commit()
    await db.refresh(mem)
    await emit_workspace_notification(
        db,
        workspace_id=ctx.workspace_id,
        event_type="member_invited",
        severity="info",
        title="New Team Member Added",
        body=f"{ctx.user.email} added a member with role '{role_name}'.",
        action_url="/dashboard/settings",
        actor_user_id=ctx.user.id,
        metadata={"member_id": mem.id, "role": role_name},
        commit=True,
    )
    return {"id": mem.id, "user_id": mem.user_id, "role": mem.role}


@router.patch("/members/{member_id}")
async def update_member_role(
    member_id: str,
    req: MemberRolePatchRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.MEMBERS_WRITE)),
) -> dict[str, Any]:
    await require_step_up_if_mfa_enabled(request, db, ctx)
    mem = (
        await db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.id == member_id,
                WorkspaceMembership.workspace_id == ctx.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise HTTPException(status_code=404, detail="Member not found")
    role_name = await _validate_workspace_role(db, ctx.workspace_id, req.role)
    if mem.role == "owner" and role_name != "owner" and await _owner_count(db, ctx.workspace_id) <= 1:
        raise HTTPException(status_code=409, detail="Cannot demote the last active owner of the workspace")

    old_role = mem.role
    mem.role = role_name
    mem.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="member.role_updated",
        resource_type="workspace_membership",
        resource_id=mem.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"old_role": old_role, "new_role": role_name},
    )
    await db.commit()
    await emit_workspace_notification(
        db,
        workspace_id=ctx.workspace_id,
        event_type="role_changed",
        severity="info",
        title="Member Role Updated",
        body=f"{ctx.user.email} updated a member role from '{old_role}' to '{role_name}'.",
        action_url="/dashboard/settings",
        actor_user_id=ctx.user.id,
        metadata={"member_id": mem.id, "old_role": old_role, "new_role": role_name},
        commit=True,
    )
    return {"id": mem.id, "user_id": mem.user_id, "role": mem.role}


@router.delete("/members/{member_id}")
async def remove_member(
    member_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.MEMBERS_WRITE)),
) -> dict[str, str]:
    mem = (
        await db.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.id == member_id,
                WorkspaceMembership.workspace_id == ctx.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise HTTPException(status_code=404, detail="Member not found")
    if mem.role == "owner" and await _owner_count(db, ctx.workspace_id) <= 1:
        raise HTTPException(status_code=409, detail="Cannot remove the last active owner of the workspace")

    await db.delete(mem)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="member.removed",
        resource_type="workspace_membership",
        resource_id=member_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"removed_user_id": mem.user_id, "previous_role": mem.role},
    )
    await db.commit()
    return {"status": "removed", "member_id": member_id}


@router.get("/audit-logs")
async def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None, max_length=120),
    actor_email: str | None = Query(default=None, max_length=200),
    resource_type: str | None = Query(default=None, max_length=80),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUDIT_READ)),
) -> dict[str, Any]:
    return await query_audit_logs(
        db,
        workspace_id=ctx.workspace_id,
        action=action,
        actor_email=actor_email,
        resource_type=resource_type,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.get("/scan-runs")
async def list_scan_runs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    service_id: str | None = Query(default=None),
    gate_decision: Literal["FAIL", "PASS", "WARN"] | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort: Literal["newest", "oldest", "gate"] = Query(default="newest"),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SCANS_READ)),
) -> dict[str, Any]:
    return await list_scan_runs_db(
        db,
        ctx.workspace_id,
        page=page,
        page_size=page_size,
        service_id=service_id,
        gate_decision=gate_decision,
        status=status,
        q=q,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
    )


@router.get("/scan-runs/export")
async def export_scan_runs(
    service_id: str | None = Query(default=None),
    gate_decision: Literal["FAIL", "PASS", "WARN"] | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort: Literal["newest", "oldest", "gate"] = Query(default="newest"),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SCANS_READ)),
) -> Response:
    """CSV of the same rows the scan-runs table would show, filtered the same way."""
    result = await list_scan_runs_db(
        db,
        ctx.workspace_id,
        page=1,
        page_size=200,
        service_id=service_id,
        gate_decision=gate_decision,
        status=status,
        q=q,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
    )
    columns = [
        "id",
        "service_name",
        "scanner_name",
        "branch",
        "git_sha",
        "status",
        "gate_decision",
        "findings_count",
        "external_run_id",
        "started_at",
    ]
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in result["items"]:
        writer.writerow(["" if row.get(col) is None else row.get(col) for col in columns])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="scan-runs-{stamp}.csv"'},
    )


@router.delete("/scan-runs/{run_id}")
async def archive_scan_run(
    run_id: str,
    reason: str | None = Query(default=None, max_length=500),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, Any]:
    result = await archive_records(
        db,
        workspace_id=ctx.workspace_id,
        record_type="scan_run",
        ids=[run_id],
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        reason=reason,
    )
    if result["count"] == 0 and run_id in result["missing"]:
        raise HTTPException(status_code=404, detail="Scan run not found")
    return {"status": "archived", "run_id": run_id, **result}


@router.get("/scan-runs/{run_id}")
async def get_scan_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SCANS_READ)),
) -> dict[str, Any]:
    run = (
        await db.execute(
            select(ScanRun).where(
                ScanRun.id == run_id,
                ScanRun.workspace_id == ctx.workspace_id,
                ScanRun.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="Scan run not found")
    return {
        "id": run.id,
        "workspace_id": run.workspace_id,
        "service_id": run.service_id,
        "scanner_name": run.scanner_name,
        "status": run.status,
        "branch": run.branch,
        "commit_sha": run.commit_sha,
        "sarif_archive_status": run.sarif_archive_status,
        "sarif_sha256": run.sarif_sha256,
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }


@router.get("/scan-runs/{run_id}/sarif")
async def download_scan_run_sarif(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SCANS_READ)),
) -> Response:
    run = (
        await db.execute(
            select(ScanRun).where(
                ScanRun.id == run_id,
                ScanRun.workspace_id == ctx.workspace_id,
                ScanRun.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if (
        run is None
        or run.sarif_archive_status != "archived"
        or not run.sarif_storage_bucket
        or not run.sarif_storage_key
    ):
        raise HTTPException(status_code=404, detail="SARIF archive not found or pruned")

    try:
        payload = await get_storage_adapter().download_bytes(
            bucket=run.sarif_storage_bucket,
            key=run.sarif_storage_key,
        )
    except StorageError as exc:
        if "not found" in str(exc).lower() or "404" in str(exc):
            raise HTTPException(status_code=404, detail="SARIF archive not found or pruned") from exc
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="sarif_downloaded",
        resource_type="scan_run",
        resource_id=run.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"scan_run_id": run.id, "sarif_sha256": run.sarif_sha256},
    )
    await db.commit()

    safe_scanner = re.sub(r"[^a-zA-Z0-9._-]+", "_", run.scanner_name or "sarif").strip("._") or "sarif"
    safe_name = f"{safe_scanner}-{run.id}.sarif.gz"
    return Response(
        content=payload,
        media_type="application/gzip",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/scan-runs/trigger", status_code=202)
async def trigger_scan_run(
    req: ScanTriggerRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SCANS_TRIGGER)),
) -> dict[str, Any]:
    return await trigger_scan_run_db(
        db,
        workspace_id=ctx.workspace_id,
        service_id=req.service_id,
        branch=req.branch,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.get("/policies")
async def list_policies(
    decision: Literal["block", "allow"] | None = Query(default=None),
    enabled: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.POLICIES_READ)),
) -> dict[str, Any]:
    """List policy definitions. `decision=block` means fail-closed, `allow` means warn-only."""
    conditions = [
        PolicyGate.workspace_id == ctx.workspace_id,
        PolicyGate.scan_run_id.is_(None),
        PolicyGate.deleted_at.is_(None),
    ]
    if decision == "block":
        conditions.append(PolicyGate.fail_closed.is_(True))
    elif decision == "allow":
        conditions.append(PolicyGate.fail_closed.is_(False))
    if enabled is not None:
        conditions.append(PolicyGate.enabled.is_(enabled))
    if q:
        conditions.append(PolicyGate.name.ilike(f"%{q}%"))
    stmt = select(PolicyGate).where(*conditions).order_by(desc(PolicyGate.evaluated_at))
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "items": [
            {
                "id": p.id,
                "workspace_id": p.workspace_id,
                "name": p.name,
                "fail_closed": p.fail_closed,
                "rules_json": dict(p.rules_json or {}),
                "enabled": p.enabled,
            }
            for p in rows
        ]
    }


@router.post("/policies", status_code=201)
async def create_policy(
    req: PolicyCreateRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.POLICIES_WRITE)),
) -> dict[str, Any]:
    pid = str(uuid4())
    pol = PolicyGate(
        id=pid,
        workspace_id=ctx.workspace_id,
        name=req.name,
        decision="pass",
        fail_closed=req.fail_closed,
        rules_json=req.rules_json,
        enabled=True,
        evaluated_at=utcnow(),
    )
    db.add(pol)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="policy.created",
        resource_type="policy_gate",
        resource_id=pid,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"name": req.name, "fail_closed": req.fail_closed},
    )
    await db.commit()
    return {
        "id": pol.id,
        "workspace_id": pol.workspace_id,
        "name": pol.name,
        "fail_closed": pol.fail_closed,
        "rules_json": dict(pol.rules_json or {}),
    }


class PolicyBulkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(min_length=1, max_length=200)
    enabled: bool


@router.post("/policies/bulk-enable")
async def bulk_enable_policies(
    req: PolicyBulkRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.POLICIES_WRITE)),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(PolicyGate).where(
                PolicyGate.workspace_id == ctx.workspace_id,
                PolicyGate.id.in_(req.ids),
                PolicyGate.scan_run_id.is_(None),
                PolicyGate.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    for pol in rows:
        pol.enabled = req.enabled
        pol.evaluated_at = utcnow()
        append_audit_log(
            db,
            workspace_id=ctx.workspace_id,
            action="policy.updated",
            resource_type="policy_gate",
            resource_id=pol.id,
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
            metadata={"fields": ["enabled"], "enabled": req.enabled, "bulk": True},
        )
    if rows:
        await db.commit()
    return {"updated": [p.id for p in rows], "updated_count": len(rows)}


@router.patch("/policies/{policy_id}")
async def update_policy(
    policy_id: str,
    req: PolicyPatchRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.POLICIES_WRITE)),
) -> dict[str, Any]:
    pol = (
        await db.execute(
            select(PolicyGate).where(
                PolicyGate.id == policy_id,
                PolicyGate.workspace_id == ctx.workspace_id,
                PolicyGate.scan_run_id.is_(None),
                PolicyGate.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if pol is None:
        raise HTTPException(status_code=404, detail="Policy not found")

    updates = req.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        setattr(pol, field_name, value)
    pol.evaluated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="policy.updated",
        resource_type="policy_gate",
        resource_id=policy_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"fields": sorted(updates.keys())},
    )
    await db.commit()
    await db.refresh(pol)
    return {
        "id": pol.id,
        "workspace_id": pol.workspace_id,
        "name": pol.name,
        "fail_closed": pol.fail_closed,
        "rules_json": dict(pol.rules_json or {}),
        "enabled": pol.enabled,
    }


@router.delete("/policies/{policy_id}")
async def delete_policy(
    policy_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, str]:
    pol = (
        await db.execute(
            select(PolicyGate).where(
                PolicyGate.id == policy_id,
                PolicyGate.workspace_id == ctx.workspace_id,
                PolicyGate.scan_run_id.is_(None),
                PolicyGate.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if pol is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    pol.deleted_at = utcnow()
    pol.deleted_by = ctx.user.id
    pol.delete_reason = "archived from policy gates page"
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="policy.archived",
        resource_type="policy_gate",
        resource_id=policy_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"name": pol.name},
    )
    await db.commit()
    return {"status": "archived", "policy_id": policy_id}
