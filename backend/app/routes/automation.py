"""Automation rules and destructive-action approvals."""

from datetime import datetime, timezone
import time
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.config import settings
from app.core.database import get_db
from app.core.metrics import inc_counter, observe_histogram, set_gauge
from app.core.rbac import Permission, require_permission
from app.models.domain import ApprovalRequest, AutomationRule
from app.services.audit_service import append_audit_log
from app.services.automation_service import RULE_TYPES, run_due_automation
from app.services.in_app_notification_service import emit_workspace_notification

router = APIRouter(prefix="/api/v1", tags=["automation"])


class RuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    rule_type: Literal["auto_triage", "auto_archive", "auto_retest", "digest", "approval"]
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)


class RulePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=120)
    enabled: bool | None = None
    config: dict[str, Any] | None = None


class ApprovalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(min_length=1, max_length=80)
    resource_type: str = Field(min_length=1, max_length=80)
    resource_id: str | None = Field(default=None, max_length=128)
    reason: str | None = Field(default=None, max_length=500)
    payload: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected"]
    reason: str | None = Field(default=None, max_length=500)


def _rule_json(row: AutomationRule) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "rule_type": row.rule_type,
        "enabled": row.enabled,
        "config": row.config_json or {},
        "last_run_at": row.last_run_at.isoformat() if row.last_run_at else None,
    }


def _approval_json(row: ApprovalRequest) -> dict[str, Any]:
    return {
        "id": row.id,
        "action": row.action,
        "resource_type": row.resource_type,
        "resource_id": row.resource_id,
        "reason": row.reason,
        "payload": row.payload_json or {},
        "status": row.status,
        "requested_by": row.requested_by,
        "requested_by_email": row.requested_by_email,
        "decided_by": row.decided_by,
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/automation/rules")
async def list_rules(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_READ)),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(AutomationRule)
            .where(AutomationRule.workspace_id == ctx.workspace_id)
            .order_by(AutomationRule.created_at.desc())
        )
    ).scalars().all()
    return {"items": [_rule_json(row) for row in rows]}


@router.post("/automation/rules", status_code=201)
async def create_rule(
    req: RuleCreate,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    exists = (
        await db.execute(
            select(AutomationRule).where(
                AutomationRule.workspace_id == ctx.workspace_id,
                AutomationRule.name == req.name,
            )
        )
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=409, detail="A rule with that name already exists")
    row = AutomationRule(
        workspace_id=ctx.workspace_id,
        name=req.name,
        rule_type=req.rule_type,
        enabled=req.enabled,
        config_json=req.config,
        created_by=ctx.user.id,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="automation.rule_created",
        resource_type="automation_rule",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"rule_type": req.rule_type, "name": req.name},
    )
    await db.commit()
    await db.refresh(row)
    return _rule_json(row)


@router.patch("/automation/rules/{rule_id}")
async def patch_rule(
    rule_id: str,
    req: RulePatch,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    row = await db.get(AutomationRule, rule_id)
    if row is None or row.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=404, detail="Automation rule not found")
    if req.name is not None:
        row.name = req.name
    if req.enabled is not None:
        row.enabled = req.enabled
    if req.config is not None:
        row.config_json = req.config
    await db.commit()
    return _rule_json(row)


@router.delete("/automation/rules/{rule_id}", status_code=204)
async def delete_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> Response:
    row = await db.get(AutomationRule, rule_id)
    if row is None or row.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=404, detail="Automation rule not found")
    await db.delete(row)
    await db.commit()
    return Response(status_code=204)


@router.post("/automation/run")
async def run_workspace_automation(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    counts = await run_due_automation(db, workspace_id=ctx.workspace_id)
    return {"status": "ok", "counts": counts}


@router.get("/cron/automation")
async def cron_automation(
    x_cron_secret: str = Header(default="", alias="X-Cron-Secret"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    expected = settings.cron_secret.strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Cron secret is not configured")
    if x_cron_secret != expected:
        raise HTTPException(status_code=401, detail="Unauthorized cron request")
    started = time.perf_counter()
    counts = await run_due_automation(db)
    observe_histogram(
        "cron_duration_seconds",
        time.perf_counter() - started,
        (0.1, 0.5, 1.0, 5.0, 15.0, 60.0),
        job="automation",
    )
    inc_counter("cron_runs_total", job="automation", status="ok")
    set_gauge("cron_last_success_timestamp_seconds", time.time(), job="automation")
    return {"status": "ok", "counts": counts}


@router.get("/approvals")
async def list_approvals(
    status: Literal["pending", "approved", "rejected", "used"] | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_READ)),
) -> dict[str, Any]:
    stmt = select(ApprovalRequest).where(ApprovalRequest.workspace_id == ctx.workspace_id)
    if status:
        stmt = stmt.where(ApprovalRequest.status == status)
    rows = (await db.execute(stmt.order_by(ApprovalRequest.created_at.desc()).limit(100))).scalars().all()
    return {"items": [_approval_json(row) for row in rows]}


@router.post("/approvals", status_code=201)
async def create_approval(
    req: ApprovalCreate,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, Any]:
    row = ApprovalRequest(
        workspace_id=ctx.workspace_id,
        action=req.action,
        resource_type=req.resource_type,
        resource_id=req.resource_id,
        reason=req.reason,
        payload_json=req.payload,
        status="pending",
        requested_by=ctx.user.id,
        requested_by_email=ctx.user.email,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="approval.requested",
        resource_type="approval_request",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"action": req.action, "resource_id": req.resource_id},
    )
    await emit_workspace_notification(
        db,
        workspace_id=ctx.workspace_id,
        event_type="approval_requested",
        severity="warning",
        title=f"Approval requested: {req.action}",
        body=f"{ctx.user.email} requested approval for {req.resource_type}.",
        action_url="/dashboard/settings",
        actor_user_id=ctx.user.id,
        target_roles=("owner",),
    )
    await db.commit()
    await db.refresh(row)
    return _approval_json(row)


@router.post("/approvals/{approval_id}/decision")
async def decide_approval(
    approval_id: str,
    req: ApprovalDecision,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    row = await db.get(ApprovalRequest, approval_id)
    if row is None or row.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="This approval has already been decided")
    if row.requested_by == ctx.user.id:
        raise HTTPException(status_code=409, detail="The requester cannot approve their own request")
    row.status = req.decision
    row.decided_by = ctx.user.id
    row.decided_at = datetime.now(timezone.utc)
    if req.reason:
        row.reason = (row.reason or "") + f"\nDecision: {req.reason}"[:500]
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action=f"approval.{req.decision}",
        resource_type="approval_request",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"action": row.action, "decision": req.decision},
    )
    await emit_workspace_notification(
        db,
        workspace_id=ctx.workspace_id,
        event_type="approval_decided",
        severity="info",
        title=f"Approval {req.decision}: {row.action}",
        body=f"Decision by {ctx.user.email}.",
        action_url="/dashboard/settings",
        actor_user_id=ctx.user.id,
        metadata={"approval_id": row.id},
    )
    await db.commit()
    return _approval_json(row)
