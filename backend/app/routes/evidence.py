from datetime import datetime, timedelta, timezone
import time
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.metrics import inc_counter, observe_histogram, set_gauge
from app.core.rbac import Permission, require_permission
from app.core.config import settings
from app.models.domain import EvidenceSchedule
from app.services.evidence_service import export_evidence_report
from app.services.in_app_notification_service import emit_workspace_notification

router = APIRouter(prefix="/api/v1", tags=["evidence"])


class EvidenceExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["markdown", "pdf"] = "markdown"
    window: str = Field(default="30d", min_length=2, max_length=16)
    service_id: str | None = Field(default=None, max_length=64)


def _build_response(content: bytes, filename: str, media_type: str, sha256: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "X-Evidence-SHA256": sha256,
            "Access-Control-Expose-Headers": "Content-Disposition, X-Evidence-SHA256",
        },
    )


@router.get("/evidence/export")
async def export_evidence_get(
    format: Literal["markdown", "pdf"] = Query(default="markdown"),
    window: str = Query(default="30d", min_length=2, max_length=16),
    service_id: str | None = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> Response:
    artifact = await export_evidence_report(
        db,
        workspace_id=ctx.workspace_id,
        fmt=format,
        window=window,
        service_id=service_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    return _build_response(artifact.content, artifact.filename, artifact.media_type, artifact.sha256)


@router.post("/evidence/export")
async def export_evidence_post(
    req: EvidenceExportRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> Response:
    artifact = await export_evidence_report(
        db,
        workspace_id=ctx.workspace_id,
        fmt=req.format,
        window=req.window,
        service_id=req.service_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    return _build_response(artifact.content, artifact.filename, artifact.media_type, artifact.sha256)


class EvidenceScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    format: Literal["markdown", "pdf"] = "markdown"
    window: str = Field(default="30d", min_length=2, max_length=16)
    service_id: str | None = Field(default=None, max_length=64)
    cadence: Literal["daily", "weekly", "monthly"] = "weekly"


def _schedule_json(row: EvidenceSchedule) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "format": row.format,
        "window": row.window,
        "service_id": row.service_id,
        "cadence": row.cadence,
        "enabled": row.enabled,
        "next_run_at": row.next_run_at.isoformat() if row.next_run_at else None,
        "last_run_at": row.last_run_at.isoformat() if row.last_run_at else None,
        "last_filename": row.last_filename,
        "last_sha256": row.last_sha256,
        "has_report": row.last_content is not None,
    }


def _next_run(cadence: str, base: datetime) -> datetime:
    days = {"daily": 1, "weekly": 7, "monthly": 30}.get(cadence, 7)
    return base + timedelta(days=days)


async def _run_schedule(
    db: AsyncSession,
    *,
    schedule: EvidenceSchedule,
    actor_id: str | None,
    actor_email: str,
) -> EvidenceSchedule:
    artifact = await export_evidence_report(
        db,
        workspace_id=schedule.workspace_id,
        fmt=schedule.format,
        window=schedule.window,
        service_id=schedule.service_id,
        actor_id=actor_id,
        actor_email=actor_email,
    )
    now = datetime.now(timezone.utc)
    schedule.last_content = artifact.content
    schedule.last_filename = artifact.filename
    schedule.last_sha256 = artifact.sha256
    schedule.last_run_at = now
    schedule.next_run_at = _next_run(schedule.cadence, now)
    await emit_workspace_notification(
        db,
        workspace_id=schedule.workspace_id,
        event_type="evidence_exported",
        severity="info",
        title=f"Scheduled evidence ready: {schedule.name}",
        body=f"{artifact.filename} is available in Evidence.",
        action_url="/dashboard/evidence",
        actor_user_id=actor_id,
        metadata={"schedule_id": schedule.id, "sha256": artifact.sha256},
    )
    return schedule


@router.get("/evidence/schedules")
async def list_evidence_schedules(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> dict:
    rows = (
        await db.execute(
            select(EvidenceSchedule)
            .where(EvidenceSchedule.workspace_id == ctx.workspace_id)
            .order_by(EvidenceSchedule.created_at.desc())
        )
    ).scalars().all()
    return {"items": [_schedule_json(row) for row in rows]}


@router.post("/evidence/schedules", status_code=201)
async def create_evidence_schedule(
    req: EvidenceScheduleCreate,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> dict:
    row = EvidenceSchedule(
        workspace_id=ctx.workspace_id,
        name=req.name,
        format=req.format,
        window=req.window,
        service_id=req.service_id,
        cadence=req.cadence,
        enabled=True,
        next_run_at=_next_run(req.cadence, datetime.now(timezone.utc)),
        created_by=ctx.user.id,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _schedule_json(row)


@router.delete("/evidence/schedules/{schedule_id}", status_code=204)
async def delete_evidence_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> Response:
    row = await db.get(EvidenceSchedule, schedule_id)
    if row is None or row.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=404, detail="Evidence schedule not found")
    await db.delete(row)
    await db.commit()
    return Response(status_code=204)


@router.post("/evidence/schedules/run-due")
async def run_due_evidence_schedules(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> dict:
    now = datetime.now(timezone.utc)
    rows = (
        await db.execute(
            select(EvidenceSchedule).where(
                EvidenceSchedule.workspace_id == ctx.workspace_id,
                EvidenceSchedule.enabled.is_(True),
                EvidenceSchedule.next_run_at <= now,
            )
        )
    ).scalars().all()
    for row in rows:
        await _run_schedule(db, schedule=row, actor_id=ctx.user.id, actor_email=ctx.user.email)
    await db.commit()
    return {"run": len(rows), "items": [_schedule_json(row) for row in rows]}


@router.post("/evidence/schedules/{schedule_id}/run")
async def run_evidence_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> dict:
    row = await db.get(EvidenceSchedule, schedule_id)
    if row is None or row.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=404, detail="Evidence schedule not found")
    await _run_schedule(db, schedule=row, actor_id=ctx.user.id, actor_email=ctx.user.email)
    await db.commit()
    return _schedule_json(row)


@router.get("/cron/evidence")
async def cron_evidence_schedules(
    x_cron_secret: str = Header(default="", alias="X-Cron-Secret"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    expected = settings.cron_secret.strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Cron secret is not configured")
    if x_cron_secret != expected:
        raise HTTPException(status_code=401, detail="Unauthorized cron request")
    started = time.perf_counter()
    now = datetime.now(timezone.utc)
    rows = (
        await db.execute(
            select(EvidenceSchedule).where(
                EvidenceSchedule.enabled.is_(True),
                EvidenceSchedule.next_run_at <= now,
            )
        )
    ).scalars().all()
    for row in rows:
        await _run_schedule(db, schedule=row, actor_id=None, actor_email="cron@system.local")
    await db.commit()
    observe_histogram(
        "cron_duration_seconds",
        time.perf_counter() - started,
        (0.1, 0.5, 1.0, 5.0, 15.0, 60.0),
        job="evidence",
    )
    inc_counter("cron_runs_total", job="evidence", status="ok")
    set_gauge("cron_last_success_timestamp_seconds", time.time(), job="evidence")
    return {"run": len(rows)}


@router.get("/evidence/schedules/{schedule_id}/download")
async def download_evidence_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.EVIDENCE_EXPORT)),
) -> Response:
    row = await db.get(EvidenceSchedule, schedule_id)
    if row is None or row.workspace_id != ctx.workspace_id:
        raise HTTPException(status_code=404, detail="Evidence schedule not found")
    if row.last_content is None:
        raise HTTPException(status_code=404, detail="This schedule has not produced a report yet")
    media_type = "application/pdf" if row.format == "pdf" else "text/markdown"
    return _build_response(row.last_content, row.last_filename or "evidence.md", media_type, row.last_sha256 or "")
